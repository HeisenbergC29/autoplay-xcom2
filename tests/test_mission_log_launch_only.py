"""#170: opt-in current log selection, without weakening ZIP safety or APXREC limits.

All files are synthetic; no private logs, SDK or game installation are needed.
"""
from pathlib import Path, PurePosixPath
import json
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from test_mission_log import LOG, TOOL, record


def zip_entry(name, size=0, mode=0, dos_attributes=0):
    """Create metadata for boundary tests without allocating large payloads."""
    entry = zipfile.ZipInfo(name)
    entry.file_size = size
    entry.external_attr = (mode << 16) | dos_attributes
    return entry


class LaunchOnlyTests(unittest.TestCase):
    """Exercise exact ZIP matching, pre-read validation and the normal CLI."""

    def setUp(self):
        """Create an isolated synthetic archive and remove it after each test."""
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.archive = self.root / 'report.zip'

    def write_zip(self, entries):
        """Write supplied name/ZipInfo and payload pairs without extracting."""
        with zipfile.ZipFile(self.archive, 'w', compression=zipfile.ZIP_DEFLATED) as output:
            for name, payload in entries:
                output.writestr(name, payload)

    def cli(self, path=None, *options):
        """Run the actual script in a separate process, not an argparse mock."""
        return subprocess.run(
            [sys.executable, str(TOOL), str(path or self.archive), *options],
            capture_output=True, text=True, timeout=60)

    def assert_metadata_rejected_before_read(self, entries, message, **limits):
        """Both modes reject even an ignored late entry before any payload read."""
        self.write_zip(entries)
        with patch.multiple(LOG, **limits) if limits else patch.object(LOG, 'MAX_LOG_BYTES', LOG.MAX_LOG_BYTES):
            for launch_only in (False, True):
                with self.subTest(launch_only=launch_only):
                    with patch.object(zipfile.ZipFile, 'read', side_effect=AssertionError('premature read')) as read:
                        with self.assertRaisesRegex(ValueError, message):
                            LOG.read_logs(self.archive, launch_only=launch_only)
                        read.assert_not_called()

    def test_exact_normalized_regular_entry_matching(self):
        """Only the current path qualifies, with existing separator/case normalization."""
        for name in ('Logs/Launch.log', 'LOGS\\LAUNCH.LOG', './Logs//Launch.log'):
            for mode in (0, stat.S_IFREG | 0o644):
                entry = zip_entry(name, mode=mode)
                normalized = LOG.validate_zip_entries([entry])[0][1]
                self.assertTrue(LOG.is_current_launch_log(entry, normalized), name)
        for name in ('Launch.log', 'Backup/Logs/Launch.log', 'Logs/Copy/Launch.log',
                     'Logs/Launch-backup.log', 'Logs/Launch.log.bak',
                     'Logs/Launch.log/', 'Logs\\Launch.log\\'):
            entry = zip_entry(name)
            normalized = LOG.validate_zip_entries([entry])[0][1]
            self.assertFalse(LOG.is_current_launch_log(entry, normalized), name)
        for mode, dos in ((stat.S_IFDIR | 0o755, 0), (stat.S_IFIFO | 0o600, 0),
                          (stat.S_IFCHR | 0o600, 0), (0, 0x10)):
            entry = zip_entry('Logs/Launch.log', mode=mode, dos_attributes=dos)
            self.assertFalse(LOG.is_current_launch_log(entry, PurePosixPath('Logs/Launch.log')))

    def test_metadata_limits_are_inclusive_and_use_original_order(self):
        """Check exact count/size boundaries with metadata only, not large allocations."""
        entries = [zip_entry('Logs/Launch.log', LOG.MAX_LOG_BYTES),
                   zip_entry('Save/fixture.XComSave', LOG.MAX_LOG_BYTES)]
        entries += [zip_entry(f'empty{i}') for i in range(LOG.MAX_ARCHIVE_ENTRIES - 2)]
        validated = LOG.validate_zip_entries(entries)
        self.assertEqual(entries, [entry for entry, _ in validated])
        self.assertEqual(PurePosixPath('Save/fixture.XComSave'), validated[1][1])
        with self.assertRaisesRegex(ValueError, 'too many entries'):
            LOG.validate_zip_entries(entries + [zip_entry('extra')])
        entries[0].file_size += 1
        with self.assertRaisesRegex(ValueError, 'size limit'):
            LOG.validate_zip_entries(entries)
        entries[0].file_size -= 1
        entries[2].file_size = 1
        with self.assertRaisesRegex(ValueError, 'size limit'):
            LOG.validate_zip_entries(entries)

    def test_all_metadata_validated_before_any_payload_read(self):
        """Unsafe names, normalized duplicates and links in ignored entries still veto."""
        current = ('Logs/Launch.log', b'x')
        cases = [
            ('Unsafe', ('../ignored.txt', b'x')),
            ('Unsafe', ('\\outside\\ignored.txt', b'x')),
            ('Unsafe', ('C:\\ignored.txt', b'x')),
            ('Unsafe', ('Logs/../ignored.txt', b'x')),
            ('Duplicate', ('logs\\LAUNCH.LOG', b'x')),
            ('symbolic links', (zip_entry('Save/link', mode=stat.S_IFLNK | 0o777), b'x')),
        ]
        for message, entry in cases:
            with self.subTest(name=str(entry[0])):
                self.assert_metadata_rejected_before_read([current, entry], message)
        self.assert_metadata_rejected_before_read(
            [current, ('Save/ignored', b'x'), ('save\\IGNORED', b'y')], 'Duplicate')

    def test_skipped_entries_still_count_toward_all_limits(self):
        """Selection never changes metadata limits for size, total bytes or entry count."""
        current = ('Logs/Launch.log', b'x')
        self.assert_metadata_rejected_before_read(
            [current, ('Save/ignored', b'12345')], 'size limit',
            MAX_LOG_BYTES=4, MAX_ARCHIVE_BYTES=20)
        self.assert_metadata_rejected_before_read(
            [current, ('Save/ignored', b'1234')], 'size limit',
            MAX_LOG_BYTES=4, MAX_ARCHIVE_BYTES=4)
        self.assert_metadata_rejected_before_read(
            [current, ('Save/ignored', b'')], 'too many entries',
            MAX_ARCHIVE_ENTRIES=1)

    def test_only_selected_file_is_read_and_decoded_and_not_extracted(self):
        """Skipped log, manifest and save payloads never enter the decoder."""
        current = record(1, 'start')
        # Backup is first and has a later ZIP timestamp: neither selects it.
        old = zip_entry('Logs/Launch-backup.log')
        old.date_time = (2026, 11, 30, 12, 0, 0)
        live = zip_entry('LOGS\\LAUNCH.LOG')
        live.date_time = (2026, 11, 29, 12, 0, 0)
        self.write_zip([(old, b'backup'), (live, current.encode('utf-16')),
                        ('Other/Launch.log', b'copy'), ('manifest.json', '{}'),
                        ('Save/fixture.XComSave', b'ignored')])
        original_read = zipfile.ZipFile.read
        read_names = []

        def observe_read(archive, entry, *args, **kwargs):
            """Capture actual entry reads while still performing native ZIP decoding."""
            read_names.append(entry.filename)
            return original_read(archive, entry, *args, **kwargs)

        with patch.object(zipfile.ZipFile, 'read', observe_read):
            with patch.object(LOG, 'decode_log', wraps=LOG.decode_log) as decode:
                logs = LOG.read_logs(self.archive, launch_only=True)
                self.assertEqual(logs, [('LOGS/LAUNCH.LOG', current)])
                self.assertEqual(['LOGS\\LAUNCH.LOG'], read_names)
                decode.assert_called_once_with(current.encode('utf-16'))
        self.assertEqual([self.archive], list(self.root.iterdir()))
        self.assertEqual(['Logs/Launch-backup.log', 'LOGS/LAUNCH.LOG', 'Other/Launch.log'],
                         [name for name, _ in LOG.read_logs(self.archive)])

    def test_decode_supported_encodings_and_replacement_policy(self):
        """Keep UTF-8, UTF-8 BOM, both UTF-16 BOMs and replacement decoding."""
        content = 'Zażółć gęślą jaźń\n' + record(1, 'start')
        variants = [content.encode('utf-8'), content.encode('utf-8-sig'),
                    b'\xff\xfe' + content.encode('utf-16-le'),
                    b'\xfe\xff' + content.encode('utf-16-be')]
        for data in variants:
            with self.subTest(prefix=data[:4]):
                self.assertEqual(content, LOG.decode_log(data))
                self.write_zip([('Logs/Launch.log', data)])
                self.assertEqual([('Logs/Launch.log', content)],
                                 LOG.read_logs(self.archive, launch_only=True))
        self.assertEqual('a\ufffd', LOG.decode_log(b'a\xff'))
        self.assertEqual('a\ufffd', LOG.decode_log(b'\xff\xfea\x00\xff'))

    def test_cli_missing_exact_entry_and_raw_input(self):
        """No timestamp fallback or path-substring selection; raw log retains default mode."""
        for name in ('Logs/Launch-backup.log', 'Other/Logs/Launch.log', 'Launch.log',
                     'Logs/Launch.log/', 'Logs\\Launch.log\\'):
            with self.subTest(name=name):
                self.write_zip([(name, record(1, 'start'))])
                result = self.cli(None, '--launch-only')
                self.assertEqual(2, result.returncode, result.stderr)
                self.assertIn('no regular Logs/Launch.log', result.stderr)
        raw = self.root / 'Launch.log'
        raw.write_text(record(1, 'start'), encoding='utf-8')
        self.assertEqual(0, self.cli(raw).returncode)
        result = self.cli(raw, '--launch-only')
        self.assertEqual(2, result.returncode)
        self.assertIn('--launch-only requires a report ZIP', result.stderr)

    def test_cli_nul_truncated_name_is_not_the_current_log(self):
        """Real ZIP metadata with NUL cannot masquerade as the exact current path.

        The stdlib writer truncates NUL itself, so patch an equal-length name
        in both the local header and central directory after writing the ZIP.
        Default all-log mode retains the existing normalized-name behavior.
        """
        placeholder = b'Logs/Launch.logXcopy.log'
        original = b'Logs/Launch.log\x00copy.log'
        payload = record(1, 'start')
        self.write_zip([(placeholder.decode('ascii'), payload)])
        raw = self.archive.read_bytes()
        self.assertEqual(2, raw.count(placeholder))
        self.archive.write_bytes(raw.replace(placeholder, original))
        with zipfile.ZipFile(self.archive) as archive:
            entry, = archive.infolist()
            self.assertEqual(original.decode('ascii'), entry.orig_filename)
            self.assertEqual('Logs/Launch.log', entry.filename)
            self.assertFalse(LOG.is_current_launch_log(entry, PurePosixPath(entry.filename)))
        selected = self.root / 'selected.json'
        failed = self.cli(None, '--launch-only', '--json', str(selected))
        self.assertEqual(2, failed.returncode, failed.stderr)
        self.assertIn('no regular Logs/Launch.log', failed.stderr)
        self.assertFalse(selected.exists())
        default = self.root / 'default.json'
        result = self.cli(None, '--json', str(default))
        self.assertEqual(0, result.returncode, result.stderr)
        report = json.loads(default.read_text(encoding='utf-8'))
        self.assertEqual(['Logs/Launch.log'], report['input_logs'])
        self.assertEqual(1, report['record_count'])
        self.assertEqual('Logs/Launch.log', report['sessions'][0]['records'][0]['log_file'])
        self.assertEqual(1, report['sessions'][0]['records'][0]['log_line'])
        self.assertEqual({self.archive, default}, set(self.root.iterdir()))

    def test_cli_selection_preserves_all_sessions_and_provenance(self):
        """Real 100002 records across two logs exceed the limit before deduplication.

        50001 valid records in each log; repeated identical records keep the JSON
        small while specifically testing the pre-dedup record limit.
        """
        start = record(1, 'start', 'mission=Fixture', session='current-a')
        second = record(1, 'start', 'mission=Fixture', session='current-b')
        # 50000 repeats + second session = 50001 valid records in current log.
        payload = (start + '\n') * 50000 + second + '\nAPXREC|broken\n'
        backup = (record(1, 'start', session='backup') + '\n') * 50001
        self.write_zip([('Logs/Launch-backup.log', backup.encode('utf-8')),
                        ('LOGS\\LAUNCH.LOG', payload.encode('utf-16'))])
        failed_json = self.root / 'failed.json'
        default = self.cli(None, '--json', str(failed_json))
        self.assertEqual(2, default.returncode, default.stderr)
        self.assertIn('analysis record limit', default.stderr)
        self.assertFalse(failed_json.exists())
        selected_json = self.root / 'selected.json'
        selected = self.cli(None, '--launch-only', '--json', str(selected_json))
        self.assertEqual(0, selected.returncode, selected.stderr)
        report = json.loads(selected_json.read_text(encoding='utf-8'))
        self.assertEqual(['LOGS/LAUNCH.LOG'], report['input_logs'])
        self.assertEqual(['current-a', 'current-b'], [s['session'] for s in report['sessions']])
        self.assertEqual(2, report['record_count'])
        self.assertEqual(49999, report['duplicate_records'])
        for session, line in zip(report['sessions'], (1, 50001)):
            self.assertEqual('LOGS/LAUNCH.LOG', session['records'][0]['log_file'])
            self.assertEqual(line, session['records'][0]['log_line'])
        self.assertEqual([{'file': 'LOGS/LAUNCH.LOG', 'line': 50002,
                           'reason': 'incomplete key=value record'}], report['malformed_records'])
        self.assertEqual({self.archive, selected_json}, set(self.root.iterdir()))

    def test_selected_log_keeps_actual_record_limit(self):
        """One selected file accepts 100000 records but rejects the 100001st."""
        text = (record(1, 'start') + '\n') * LOG.MAX_RECORDS
        self.write_zip([('Logs/Launch.log', text)])
        report = LOG.analyze_logs(LOG.read_logs(self.archive, launch_only=True))
        self.assertEqual(1, report['record_count'])
        self.assertEqual(LOG.MAX_RECORDS - 1, report['duplicate_records'])
        self.write_zip([('Logs/Launch.log', text + record(1, 'start') + '\n')])
        result = self.cli(None, '--launch-only')
        self.assertEqual(2, result.returncode, result.stderr)
        self.assertIn('analysis record limit', result.stderr)

    def test_cli_metadata_errors_even_with_flag(self):
        """Normal CLI reports unsafe skipped paths and duplicates, rather than a traceback."""
        for name, error in (('../ignored', 'Unsafe ZIP entry path'),
                            ('logs\\LAUNCH.LOG', 'Duplicate ZIP entry name')):
            self.write_zip([('Logs/Launch.log', record(1, 'start')), (name, b'x')])
            result = self.cli(None, '--launch-only')
            self.assertEqual(2, result.returncode)
            self.assertIn(error, result.stderr)
            self.assertNotIn('Traceback', result.stderr)

    def test_default_and_selected_report_are_equal_when_only_current_log_exists(self):
        """No report or scoring changes when selection does not remove any log."""
        self.write_zip([('Logs/Launch.log', record(1, 'start') + '\n' +
                         record(2, 'end', 'outcome=win')), ('manifest.json', '{}')])
        default = LOG.analyze_logs(LOG.read_logs(self.archive))
        selected = LOG.analyze_logs(LOG.read_logs(self.archive, launch_only=True))
        self.assertEqual(default, selected)


if __name__ == '__main__':
    unittest.main()
