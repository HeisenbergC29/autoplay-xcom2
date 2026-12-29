"""Keep all active runtime recording markers on the same revision.

Source contracts and synthetic analyzer integration only; not a native WOTC
build or proof that the new DLL/UnrealScript package ran in the game.
"""
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile

from test_mission_log import TOOL, record
from test_ui_gating import CHECKS, function_body

CLASSES = Path(__file__).resolve().parents[1] / 'AutoplayXCom2/Src/AutoplayXCom2/Classes'
REVISION = 'mission-report-v204'


class RecordingRevisionTests(unittest.TestCase):
    """Cover every active marker and compatibility of historical recordings."""

    def test_all_active_runtime_revision_literals(self):
        """Detect stale, mismatched, missing or extra revision emissions in UC."""
        expected = {
            'APX_MissionRecorder.uc': [REVISION],
            'APX_UITacticalControl.uc': [REVISION] * 4,
            'X2DownloadableContentInfo_AutoplayXCom2.uc': [REVISION] * 2,
        }
        actual = {}
        for path in CLASSES.glob('*.uc'):
            source = CHECKS.without_comments(path.read_text(encoding='utf-8-sig'))
            markers = re.findall(r'revision=(mission-report-v\d+)', source)
            if markers:
                actual[path.name] = markers
        self.assertEqual(expected, actual)

    def test_revision_on_each_active_emission_path(self):
        """Check startup, immediate/deferred reveal, HUD polling/end and MP paths."""
        cases = (
            ('APX_MissionRecorder.uc', 'Start', (
                '"|revision=' + REVISION + '|full_intel_enabled="',
            )),
            ('APX_UITacticalControl.uc', 'InitAutoplayControl', (
                '"Full intel|revision=' + REVISION + '|enabled=True|map_revealed=True"',
                '"HUD score polling|revision=' + REVISION + '|stable_interval_seconds=',
            )),
            ('APX_UITacticalControl.uc', 'Tick', (
                '"Full intel|revision=' + REVISION + '|enabled=True|map_revealed=True"',
            )),
            ('APX_UITacticalControl.uc', 'QuiescePostMissionHUD', (
                '"HUD quiesced after native tactical end|revision=' + REVISION + '"',
            )),
            ('X2DownloadableContentInfo_AutoplayXCom2.uc', 'OnPostTemplatesCreated', (
                '"MP visualization patch|revision=' + REVISION + '|status=manager_unavailable"',
                '"MP visualization patch|revision=' + REVISION + '|templates="',
            )),
        )
        for filename, method, tokens in cases:
            with self.subTest(filename=filename, method=method):
                body = function_body((CLASSES / filename).read_text(encoding='utf-8-sig'), method)
                for token in tokens:
                    self.assertEqual(1, body.count(token), token)
                self.assertEqual(len(tokens), body.count('revision=' + REVISION))

    def test_cli_preserves_historical_and_current_recordings(self):
        """Analyze bounded ZIPs containing historical reports and the current revision.

        Every recording retains its exact revision within the APXREC v=1 schema.
        """
        expected_logs = {
            'mission-report-v58': 'Logs/Launch-backup-58.log',
            'mission-report-v59': 'Logs/Launch-backup-59.log',
            'mission-report-v60': 'Logs/Launch-backup-60.log',
            'mission-report-v63': 'Logs/Launch-backup-63.log',
            'mission-report-v64': 'Logs/Launch-backup-64.log',
            'mission-report-v65': 'Logs/Launch-backup-65.log',
            'mission-report-v66': 'Logs/Launch-backup-66.log',
            'mission-report-v67': 'Logs/Launch-backup-67.log',
            'mission-report-v68': 'Logs/Launch-backup-68.log',
            'mission-report-v69': 'Logs/Launch-backup-69.log',
            'mission-report-v70': 'Logs/Launch-backup-70.log',
            'mission-report-v71': 'Logs/Launch-backup-71.log',
            'mission-report-v72': 'Logs/Launch-backup-72.log',
            'mission-report-v73': 'Logs/Launch-backup-73.log',
            'mission-report-v74': 'Logs/Launch-backup-74.log',
            'mission-report-v75': 'Logs/Launch-backup-75.log',
            'mission-report-v76': 'Logs/Launch-backup-76.log',
            'mission-report-v77': 'Logs/Launch-backup-77.log',
            'mission-report-v78': 'Logs/Launch-backup-78.log',
            'mission-report-v79': 'Logs/Launch-backup-79.log',
            'mission-report-v80': 'Logs/Launch-backup-80.log',
            'mission-report-v81': 'Logs/Launch-backup-81.log',
            'mission-report-v82': 'Logs/Launch-backup-82.log',
            'mission-report-v83': 'Logs/Launch-backup-83.log',
            'mission-report-v84': 'Logs/Launch-backup-84.log',
            'mission-report-v85': 'Logs/Launch-backup-85.log',
            'mission-report-v86': 'Logs/Launch-backup-86.log',
            'mission-report-v87': 'Logs/Launch-backup-87.log',
            'mission-report-v88': 'Logs/Launch-backup-88.log',
            'mission-report-v89': 'Logs/Launch-backup-89.log',
            'mission-report-v90': 'Logs/Launch-backup-90.log',
            'mission-report-v91': 'Logs/Launch-backup-91.log',
            'mission-report-v92': 'Logs/Launch-backup-92.log',
            'mission-report-v93': 'Logs/Launch-backup-93.log',
            'mission-report-v94': 'Logs/Launch-backup-94.log',
            'mission-report-v95': 'Logs/Launch-backup-95.log',
            'mission-report-v96': 'Logs/Launch-backup-96.log',
            'mission-report-v98': 'Logs/Launch-backup-98.log',
            'mission-report-v97': 'Logs/Launch-backup-97.log',
            'mission-report-v99': 'Logs/Launch-backup-99.log',
            'mission-report-v100': 'Logs/Launch-backup-100.log',
            'mission-report-v101': 'Logs/Launch-backup-101.log',
            'mission-report-v102': 'Logs/Launch-backup-102.log',
            'mission-report-v103': 'Logs/Launch-backup-103.log',
            'mission-report-v104': 'Logs/Launch-backup-104.log',
            'mission-report-v105': 'Logs/Launch-backup-105.log',
            'mission-report-v106': 'Logs/Launch-backup-106.log',
            'mission-report-v107': 'Logs/Launch-backup-107.log',
            'mission-report-v108': 'Logs/Launch-backup-108.log',
            'mission-report-v109': 'Logs/Launch-backup-109.log',
            'mission-report-v110': 'Logs/Launch-backup-110.log',
            'mission-report-v111': 'Logs/Launch-backup-111.log',
            'mission-report-v112': 'Logs/Launch-backup-112.log',
            'mission-report-v113': 'Logs/Launch-backup-113.log',
            'mission-report-v114': 'Logs/Launch-backup-114.log',
            'mission-report-v115': 'Logs/Launch-backup-115.log',
            'mission-report-v116': 'Logs/Launch-backup-116.log',
            'mission-report-v117': 'Logs/Launch-backup-117.log',
            'mission-report-v118': 'Logs/Launch-backup-118.log',
            'mission-report-v119': 'Logs/Launch-backup-119.log',
            'mission-report-v120': 'Logs/Launch-backup-120.log',
            'mission-report-v121': 'Logs/Launch-backup-121.log',
            'mission-report-v125': 'Logs/Launch-backup-125.log',
            'mission-report-v126': 'Logs/Launch-backup-126.log',
            'mission-report-v127': 'Logs/Launch-backup-127.log',
            'mission-report-v128': 'Logs/Launch-backup-128.log',
            'mission-report-v129': 'Logs/Launch-backup-129.log',
            'mission-report-v130': 'Logs/Launch-backup-130.log',
            'mission-report-v131': 'Logs/Launch-backup-131.log',
            'mission-report-v132': 'Logs/Launch-backup-132.log',
            'mission-report-v133': 'Logs/Launch-backup-133.log',
            'mission-report-v134': 'Logs/Launch-backup-134.log',
            'mission-report-v135': 'Logs/Launch-backup-135.log',
            'mission-report-v136': 'Logs/Launch-backup-136.log',
            'mission-report-v137': 'Logs/Launch-backup-137.log',
            'mission-report-v138': 'Logs/Launch-backup-138.log',
            'mission-report-v139': 'Logs/Launch-backup-139.log',
            'mission-report-v140': 'Logs/Launch-backup-140.log',
            'mission-report-v141': 'Logs/Launch-backup-141.log',
            'mission-report-v142': 'Logs/Launch-backup-142.log',
            'mission-report-v143': 'Logs/Launch-backup-143.log',
            'mission-report-v144': 'Logs/Launch-backup-144.log',
            'mission-report-v145': 'Logs/Launch-backup-145.log',
            'mission-report-v146': 'Logs/Launch-backup-146.log',
            'mission-report-v147': 'Logs/Launch-backup-147.log',
            'mission-report-v148': 'Logs/Launch-backup-148.log',
            'mission-report-v149': 'Logs/Launch-backup-149.log',
            'mission-report-v150': 'Logs/Launch-backup-150.log',
            'mission-report-v151': 'Logs/Launch-backup-151.log',
            'mission-report-v152': 'Logs/Launch-backup-152.log',
            'mission-report-v153': 'Logs/Launch-backup-153.log',
            'mission-report-v154': 'Logs/Launch-backup-154.log',
            'mission-report-v155': 'Logs/Launch-backup-155.log',
            'mission-report-v156': 'Logs/Launch-backup-156.log',
            'mission-report-v157': 'Logs/Launch-backup-157.log',
            'mission-report-v158': 'Logs/Launch-backup-158.log',
            'mission-report-v159': 'Logs/Launch-backup-159.log',
            'mission-report-v160': 'Logs/Launch-backup-160.log',
            'mission-report-v161': 'Logs/Launch-backup-161.log',
            'mission-report-v162': 'Logs/Launch-backup-162.log',
            'mission-report-v163': 'Logs/Launch-backup-163.log',
            'mission-report-v164': 'Logs/Launch-backup-164.log',
            'mission-report-v165': 'Logs/Launch-backup-165.log',
            'mission-report-v166': 'Logs/Launch-backup-166.log',
            'mission-report-v167': 'Logs/Launch-backup-167.log',
            'mission-report-v168': 'Logs/Launch-backup-168.log',
            'mission-report-v169': 'Logs/Launch-backup-169.log',
            'mission-report-v170': 'Logs/Launch-backup-170.log',
            'mission-report-v171': 'Logs/Launch-backup-171.log',
            'mission-report-v172': 'Logs/Launch-backup-172.log',
            'mission-report-v173': 'Logs/Launch-backup-173.log',
            'mission-report-v174': 'Logs/Launch-backup-174.log',
            'mission-report-v175': 'Logs/Launch-backup-175.log',
            'mission-report-v176': 'Logs/Launch-backup-176.log',
            'mission-report-v177': 'Logs/Launch-backup-177.log',
            'mission-report-v178': 'Logs/Launch-backup-178.log',
            'mission-report-v179': 'Logs/Launch-backup-179.log',
            'mission-report-v180': 'Logs/Launch-backup-180.log',
            'mission-report-v181': 'Logs/Launch-backup-181.log',
            'mission-report-v182': 'Logs/Launch-backup-182.log',
            'mission-report-v183': 'Logs/Launch-backup-183.log',
            'mission-report-v184': 'Logs/Launch-backup-184.log',
            'mission-report-v185': 'Logs/Launch-backup-185.log',
            'mission-report-v186': 'Logs/Launch-backup-186.log',
            'mission-report-v187': 'Logs/Launch-backup-187.log',
            'mission-report-v188': 'Logs/Launch-backup-188.log',
            'mission-report-v189': 'Logs/Launch-backup-189.log',
            'mission-report-v190': 'Logs/Launch-backup-190.log',
            'mission-report-v191': 'Logs/Launch-backup-191.log',
            'mission-report-v192': 'Logs/Launch-backup-192.log',
            'mission-report-v193': 'Logs/Launch-backup-193.log',
            'mission-report-v194': 'Logs/Launch-backup-194.log',
            'mission-report-v195': 'Logs/Launch-backup-195.log',
            'mission-report-v196': 'Logs/Launch-backup-196.log',
            'mission-report-v197': 'Logs/Launch-backup-197.log',
            'mission-report-v198': 'Logs/Launch-backup-198.log',
            'mission-report-v199': 'Logs/Launch-backup-199.log',
            'mission-report-v200': 'Logs/Launch-backup-200.log',
            'mission-report-v201': 'Logs/Launch-backup-201.log',
            REVISION: 'Logs/Launch.log',
        }
        # Exercise each historical revision alongside the current marker
        # without exceeding the analyzer's unchanged archive entry limit.
        current = expected_logs.pop(REVISION)
        history = list(expected_logs.items())
        for offset in range(0, len(history), 31):
            with self.subTest(offset=offset):
                self.check_archive(dict(history[offset:offset + 31]) | {REVISION: current})

    def check_archive(self, expected_logs):
        """Check session, revision and source-line identity for each file in one ZIP."""
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            archive = root / 'report.zip'
            output = root / 'report.json'
            with zipfile.ZipFile(archive, 'w') as bundle:
                for revision, filename in expected_logs.items():
                    lines = [
                        record(1, 'start', 'mission=ChallengeAbductionGasStation|revision=' + revision,
                               session=revision),
                        record(2, 'end', 'outcome=win', session=revision),
                    ]
                    bundle.writestr(filename, '\n'.join(lines))
            result = subprocess.run([sys.executable, str(TOOL), str(archive), '--json', str(output)],
                                    capture_output=True, text=True, timeout=60)
            self.assertEqual(0, result.returncode, result.stderr)
            report = json.loads(output.read_text(encoding='utf-8'))
            self.assertEqual(1, report['format_version'])
            self.assertEqual(2 * len(expected_logs), report['record_count'])
            self.assertEqual([], report['malformed_records'])
            self.assertEqual(0, report['duplicate_records'])
            self.assertCountEqual(expected_logs, [session['session'] for session in report['sessions']])
            for session in report['sessions']:
                self.assertEqual('win', session['outcome'])
                start = session['records'][0]
                self.assertEqual(1, start['v'])
                self.assertEqual(session['session'], start['revision'])
                self.assertEqual(expected_logs[session['session']], start['log_file'])
                self.assertEqual(1, start['log_line'])


if __name__ == '__main__':
    unittest.main()
