"""Run Hunker Down reconciliation from committed UC history through the public report CLI."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from types import SimpleNamespace as NS
import unittest
import zipfile

from test_live_unit_stats import translate_body
from test_mission_log import LOG, TOOL
from test_overwatch_orders import DRAIN, END, MANUAL, PHASE, STOP, records
import test_recorder_native_damage as native
from test_ui_gating import CLASSES, function_body

H = LOG.HUNKER
ORDER = 'chosen|kind=action|accepted=True|unit=7|ability=HunkerDown|target=7'
ACTIVATION = ('result|source=7|source_scope=friendly|ability=HunkerDown|turn=1|history=11'
              '|hit=eHit_Success|target=7|hunker_after=True|burning_before=False|burning_after=False')
ATTACK = ('result|source=91|source_scope=visible_enemy|ability=Attack|turn=1|history=13'
          '|target=7|hit=eHit_Miss|hunker_roster=7|squad_target=True|defense_test=possible')
PARTNER = ATTACK.replace('target=7', 'target=8')


def report(*events, **kwargs):
    """Use the same phase, integrity and record parsing paths as the CLI."""
    return LOG.summarize_session('fixture', records('start', *events), **kwargs)['hunker_down']


def one_order(*events, **kwargs):
    """Require a single accepted order in a synthetic turn."""
    order, = report(PHASE, ORDER, ACTIVATION, *events, **kwargs)['orders']
    return order


class ObservationTests(unittest.TestCase):
    """Exercise all matching helpers, including incomplete and conflicting observations."""

    def test_zero_one_multiple(self):
        """A miss is a real attempt. Damage rows never supply extra attempts."""
        variants = ((), (ATTACK,), (ATTACK, ATTACK.replace('history=13', 'history=14')))
        for count, events in enumerate(variants):
            summary = report(PHASE, ORDER, ACTIVATION, *events, 'damage_result|history=13|target=7', DRAIN)
            status = ('zero', 'one', 'multiple')[count]
            self.assertEqual(1, summary[status])
            self.assertEqual(0, summary['unconfirmed'])
            self.assertEqual((count, status), (summary['orders'][0]['observed_self'], summary['orders'][0]['status']))
            self.assertNotIn('mistake', ' '.join(H.summary_lines(summary)))

    def test_membership_and_unseen_actor(self):
        """Neither a corpse nor a hidden or malformed source is a proven attack on our squad."""
        old = dict(event='result', history=13, source=91, target=8, source_scope='visible_enemy', seq=12,
                   target_hp_before=5, damage_group='13:8')
        self.assertIsNone(H.classify_target(dict(old, target_hp_before=0), LOG.PATROL))
        self.assertIsNone(H.classify_target(dict(old, damage_group='13:9'), LOG.PATROL))
        self.assertEqual('unknown', H.classify_target(old, LOG.PATROL)['defense'])
        for changes in (dict(source=0), dict(source_scope='unseen_other')):
            self.assertEqual('unclassified', H.classify_target(dict(old, **changes), LOG.PATROL)['defense'])
        hidden = ATTACK.replace('visible_enemy', 'unseen_other').replace('source=91', 'source=0')
        order = one_order(hidden, DRAIN)
        self.assertEqual(('unconfirmed', 'unclassified_action', []),
                         (order['status'], order['reason'], order['attacks']))

    def test_one_area_action_hits_several_people(self):
        """Secondary rows can precede their primary without duplicating a target or activation."""
        secondary = PARTNER.replace('result|', 'result_target|')
        order = one_order(secondary, ATTACK, secondary, secondary.replace('target=8', 'target=9'), DRAIN)
        self.assertEqual(('one', 1, 1, 1, {8: 1, 9: 1}),
                         (order['status'], order['observed_actions'], order['observed_self'],
                          order['observed_partner'], order['by_partner']))
        self.assertEqual(3, len(order['attacks'][0]['targets']))
        frame = H.incoming_frame(records(secondary), LOG.PATROL)
        self.assertEqual('missing_primary', frame['issue'])

    def test_cursor_partner_only_and_later_emission(self):
        """A cursor primary may have no target. Delayed output stays tied to native history."""
        primary = ATTACK.split('|target=')[0] + '|target=0|hunker_roster=7'
        secondary = PARTNER.replace('result|', 'result_target|')
        order = one_order(DRAIN, secondary, primary)
        self.assertEqual(('zero', 1, {8: 1}), (order['status'], order['observed_partner'], order['by_partner']))
        self.assertEqual(11, order['activation_history'])
        self.assertEqual(13, order['attacks'][0]['history'])

    def test_control_end_and_effect_expiry(self):
        """An attack in another turn or after a confirmed early loss is outside the stance."""
        expired = PARTNER.replace('roster=7', 'roster=none')
        later = ATTACK.replace('history=13', 'history=16')
        next_turn = later.replace('turn=1', 'turn=2').replace('history=16', 'history=22')
        order = one_order(expired, later, next_turn, DRAIN)
        self.assertEqual((13, 'zero', 0), (order['inactive_before'], order['status'], order['observed_actions']))
        self.assertEqual('zero', one_order(next_turn)['status'])
        self.assertEqual('one', one_order(ATTACK, END)['status'])
        self.assertEqual('unconfirmed', one_order(ATTACK, END.replace('pending=0', 'pending=1'))['status'])

    def test_history_continuity(self):
        """A closed, drained window is required for negative claims and exact totals."""
        missing = 'patrol_history_gap|first=15|last=18'
        for events, issue in (
            ((), 'turn_not_drained'), ((STOP, DRAIN), 'autoplay_stopped'), ((MANUAL, DRAIN), 'autoplay_stopped'),
            ((missing, DRAIN), 'missing_history'), (('marker|kind=autoplay_stop', DRAIN), 'undated_pause'),
            ((missing.replace('first=15', 'first=25'), DRAIN), 'invalid_history_gap'),
            ((DRAIN.replace('history_drained=22', 'history_drained=12'),), 'turn_not_drained'),
            (('limit', END), 'turn_not_drained'), (('recording_context_lost', END), 'turn_not_drained'),
        ):
            with self.subTest(issue=issue):
                order = one_order(ATTACK, *events)
                self.assertEqual(('unconfirmed', issue, 1), (order['status'], order['reason'], order['observed_self']))
        self.assertEqual('zero', one_order(DRAIN, 'limit', END)['status'])
        self.assertEqual('conflicting_records', one_order(DRAIN, conflicting_records=True)['reason'])
        self.assertEqual('malformed_record', one_order(DRAIN, invalid_damage_sequences={4})['reason'])

    def test_coverage_and_boundary_helpers(self):
        """History gaps before the order are harmless. A second order closes only the first interval."""
        rows = records(PHASE, ORDER, ACTIVATION, 'patrol_history_gap|first=2|last=10', DRAIN)
        evidence, issue = H.coverage(rows, LOG.PATROL, None)
        self.assertIsNone(issue)
        order, = LOG.ORDERS.read_orders(rows, LOG.PATROL, {'hunkerdown'})
        self.assertEqual((21, None), H.window(order, None, evidence, LOG.PATROL))
        self.assertEqual((15, 'new_order'), H.window(order, 15, evidence, LOG.PATROL))

    def test_fire_intent_and_effect_independent_of_attack_count(self):
        """Extinction, remaining flames, original intent and absent evidence are different."""
        self.assertEqual('intended', H.fire_outcome({}, True))
        self.assertEqual('unknown', H.fire_outcome({}, False))
        self.assertEqual('still_burning', H.fire_outcome(dict(burning_before=True, burning_after=True), True))
        fire = ACTIVATION.replace('burning_before=False', 'burning_before=True')
        summary = report(PHASE, ORDER+'|reason=extinguish_burning', fire, PARTNER, DRAIN)
        self.assertEqual((1, 1), (summary['extinguished'], summary['zero']))
        self.assertIn('fire=extinguished', ' '.join(H.summary_lines(summary)))

    def test_older_results_never_certify_the_effect(self):
        """Preserve historical target facts without inventing activation or hit rules."""
        legacy = ACTIVATION.split('|hunker_after=')[0]
        old = PARTNER.split('|hunker_roster=')[0] + '|damage_group=13:8|target_hp_before=3'
        order, = report(PHASE, ORDER, legacy, old, DRAIN)['orders']
        self.assertEqual(('result_only', 'unconfirmed', 'stance_unverified', 1),
                         (order['stance'], order['status'], order['reason'], order['observed_partner']))
        self.assertEqual('unknown', order['attacks'][0]['targets'][0]['defense'])

    def test_uncertain_snapshots_and_multiple_orders(self):
        """Never reuse an arm across soldiers, missing clocks or competing orders."""
        for data, reason in ((ACTIVATION.replace('target=7', 'target=8'), 'ambiguous_activation'),
                             (ACTIVATION.replace('True', 'False'), 'stance_not_applied'),
                             (ACTIVATION.replace('source=7', 'source=8'), 'missing_activation')):
            self.assertEqual(reason, report(PHASE, ORDER, data, DRAIN)['orders'][0]['reason'])
        for event, reason in ((ATTACK.replace('roster=7', 'roster=unknown'), 'missing_snapshot'),
                              (ATTACK.replace('history=13', 'history=-1'), 'missing_result_clock'),
                              (ATTACK+'|incomplete_targets=True', 'incomplete_targets')):
            self.assertEqual(reason, one_order(event, DRAIN)['reason'])
        two = report(PHASE, ORDER, ORDER, ACTIVATION, DRAIN)
        self.assertEqual(2, two['unconfirmed'])
        self.assertEqual('overlapping_orders', two['orders'][0]['reason'])
        self.assertFalse(H.summary_lines(report(PHASE, ORDER.replace('True', 'False'), ACTIVATION, DRAIN)))

    def test_resolved_attempts_and_attack_rules(self):
        """Separate bypass from unknown mechanics. Ignore provisional, support and unrolled rows."""
        rows = [ATTACK.replace('history=13', f'history={n}').replace('possible', rule)
                for n, rule in enumerate(('bypass', 'unknown', 'possible', 'not_attack', 'no_roll'), 13)]
        provisional = ATTACK.replace('history=13', 'history=12')+'|interruption=eInterruptionStatus_Interrupt'
        order = one_order(provisional, *reversed(rows), DRAIN)
        self.assertEqual(('multiple', 3, 1, 1, 1), (order['status'], order['observed_self'],
                         order['defense_bypassed'], order['defense_unknown'], order['defense_possible']))
        self.assertEqual([13, 14, 15], [r['history'] for r in order['attacks']])

    def test_concurrent_stances(self):
        """Two stances can witness the same event, credited to the correct self and partner."""
        ally_order = ORDER.replace('unit=7', 'unit=8').replace('target=7', 'target=8')
        ally_cast = ACTIVATION.replace('source=7', 'source=8').replace('target=7', 'target=8').replace('11', '12')
        result = report(PHASE, ORDER, ally_order, ally_cast, ATTACK.replace('roster=7', 'roster=7,8'),
                        ACTIVATION, DRAIN)
        self.assertEqual((1, 1), (result['zero'], result['one']))
        self.assertEqual({7: 1}, result['orders'][1]['by_partner'])

    def test_conflicts_and_missing_membership_cannot_create_a_zero(self):
        """A duplicated primary or a broken target record may prevent an exact total."""
        for rows, reason in (((ATTACK, PARTNER), 'conflicting_frame'),
                             ((ATTACK.replace('|squad_target=True', ''),), 'missing_membership'),
                             ((ATTACK.replace('|defense_test=possible', ''),), 'incomplete_target')):
            order = one_order(*rows, DRAIN)
            self.assertEqual(('unconfirmed', reason), (order['status'], order['reason']))

    def test_partial_work_is_not_a_zero(self):
        """Bound pathological overlapping windows while retaining an explicit failure reason."""
        timeline = H.index_timeline(records(ACTIVATION, ATTACK), LOG.PATROL)
        self.assertEqual(11, timeline.activations[1, 7][0][0])
        timeline.remaining = 1
        order = dict(turn=1, activation_history=11, unit=7, attacks=[])
        self.assertEqual('observation_budget', H.observe_attacks(order, timeline, 21, None))
        H.annotate(order, 'observation_budget')
        self.assertEqual('unconfirmed', order['status'])

def member(number, *, protected=False, burning=False, owner=7, hp=6):
    """Provide one historical local soldier or a visible hostile with the stock observer API."""
    person = native.unit(number, owner=owner, hp=hp)
    person.GetTeam = lambda: 'xcom' if owner == 7 else 'other'
    person.bRemovedFromPlay = False
    person.IsCivilian = lambda: False
    person.GetMyTemplate = lambda: NS(bIsCosmetic=False)
    person.IsHunkeredDown = lambda: protected
    person.IsBurning = lambda: burning
    return person


def calculation(cls='StandardAim', **changes):
    """Expose the flags consulted by the recorder, independent of ability names."""
    fields = dict(Class='X2AbilityToHitCalc_'+cls, bMultiTargetOnly=False, bOnlyMultiHitWithSuccess=False,
                  bGuaranteedHit=False, bIndirectFire=False, DefenderStat='will')
    fields.update(changes)
    return NS(Hostility='offensive', AbilityToHitCalc=NS(**fields))


def bind_hunker(api):
    """Compile the real UC methods in the production history-drain fixture's namespace."""
    for name, args, defaults in (
        ('IsHunkerSquadMember', 'Soldier', ''),
        ('HunkerActivationFields', 'SourceID,BeforeIndex,ResultIndex', ''),
        ('HunkerRosterAt', 'BeforeIndex', 'Checked=0; Roster="";'),
        ('HunkerDefenseRule', 'Template,bSecondary,bPrimaryMiss', ''),
        ('VisibleDefenseRule', 'Context,ResultIndex,bSecondary', ''),
        ('HunkerResultFields', 'Context,SourceScope,TargetID,BeforeIndex,ResultIndex,bSecondary', 'Fields="";'),
    ):
        source = (CLASSES / 'APX_HunkerDefense.uc').read_text() if name == 'HunkerDefenseRule' else native.recorder.SOURCE
        body = function_body(source, name).replace("class'APX_HunkerDefense'.static.", '')
        body = re.sub(r"foreach RecordedHistory.IterateByClassType\(class'XComGameState_Unit', Soldier,\s*"
                      r"eReturnType_Reference, false, BeforeIndex\)", 'for Soldier in RosterAt(BeforeIndex)', body)
        body = body.replace('if (++Checked > 256)', 'Checked += 1; if (Checked > 256)')
        body = body.replace("class'XComGameStateContext_Ability'.static.IsHitResultMiss", 'IsMiss')
        body = re.sub(r"class'(X2AbilityToHitCalc_\w+)'", r"'\1'", body)
        # Preserve the literal lowercase roster sentinel when translating the UC null keyword.
        code = f'def {name}({args}):\n' + translate_body(native.adapt_uc(defaults+body)).replace('"None"', '"none"')
        exec(compile(code, f'APX_MissionRecorder.uc:{name}', 'exec'), api)


class RecorderChoiceTests(unittest.TestCase):
    """Bridge the actual recording functions to parsed rows and the public CLI."""

    def setUp(self):
        """Begin a session before the order with a burning soldier and a squadmate."""
        self.fx = native.NativeDamageRecorderTests()
        self.fx.setUp()
        self.history, self.api = self.fx.history, self.fx.uc
        self.api.update(eTeam_XCom='xcom', eHostility_Offensive='offensive', eStat_Defense='defense',
                        XComGameState_Ability=lambda obj: obj if hasattr(obj, 'OwnerStateObject') else None,
                        X2AbilityToHitCalc_StatCheck_UnitVsUnit=lambda obj: obj if obj.Class.endswith('UnitVsUnit') else None,
                        X2AbilityToHitCalc_StandardAim=lambda obj: obj if 'Standard' in obj.Class else None,
                        IsMiss=lambda hit: hit == 'eHit_Miss', RosterAt=self.roster)
        bind_hunker(self.api)
        self.history.put(10, native.NativeContext('other'), (member(2, burning=True), member(3)))
        self.api['Emit']('start', '|mission=test|revision=mission-report-v116')
        self.api['Emit']('phase', '|history=10|history_drained=10|phase=decision|turn=4')
        self.api['Emit']('chosen', '|kind=action|accepted=True|unit=2|target=2|ability=HunkerDown|reason=extinguish_burning')
        cast = native.NativeContext('ability', 2, 2)
        cast.InputContext.AbilityTemplateName = 'HunkerDown'
        self.history.put(11, cast, (member(2, protected=True),))

    def roster(self, history):
        """Resolve the squad at the requested frame, even if the current state differs."""
        return [self.history.GetGameStateForObjectID(i, 'reference', history) for i in (2, 3)]

    def incoming(self, history, target, template, *, visible=True, extra=(), changed=()):
        """Install one independently named resolved hostile attack with optional extra targets."""
        ctx = native.NativeContext('ability', 80, target, extra)
        ctx.InputContext.AbilityRef = native.ref(101)
        ability = NS(ObjectID=101, OwnerStateObject=native.ref(80), GetMyTemplateName=lambda: 'FrameAttack',
                     GetMyTemplate=lambda: template)
        self.history.put(history, ctx, changed, objects=(ability,))
        if visible:
            self.history.visibility[history] = (80,)
        return ctx

    def test_defense_rules_use_calculations(self):
        """Distinguish direct aim, melee, guaranteed attacks, contests and conditional secondary rolls."""
        rule = self.api['HunkerDefenseRule']
        for template, expected in ((None, 'unclassified'), (calculation('DeadEye'), 'bypass'),
                                   (calculation('Custom'), 'unknown'), (calculation('StandardMelee'), 'possible'),
                                   (calculation(bIndirectFire=True), 'bypass'),
                                   (calculation(bGuaranteedHit=True), 'bypass'),
                                   (calculation('StatCheck_UnitVsUnit'), 'bypass'),
                                   (calculation('StatCheck_UnitVsUnit', DefenderStat='defense'), 'possible'),
                                   (NS(Hostility='neutral'), 'not_attack')):
            self.assertEqual(expected, rule(template, False, False))
        self.assertEqual('no_roll', rule(calculation(bOnlyMultiHitWithSuccess=True), True, True))
        self.assertEqual('no_roll', rule(calculation(bMultiTargetOnly=True), False, False))
        self.assertEqual('possible', rule(calculation(bMultiTargetOnly=True), True, False))

    def test_membership_and_historical_roster(self):
        """Read only living squadmates at the pre-attack frame. Oversized snapshots are unknown."""
        check = self.api['IsHunkerSquadMember']
        self.assertTrue(check(member(2)))
        for entity in (None, member(2, hp=0), member(2, owner=8)):
            self.assertFalse(check(entity))
        self.assertEqual('none', self.api['HunkerRosterAt'](10))
        self.assertEqual('2', self.api['HunkerRosterAt'](11))
        self.api['RosterAt'] = lambda _: [member(2, protected=True)] * 257
        self.assertEqual('unknown', self.api['HunkerRosterAt'](11))

    def test_hidden_source_is_never_inspected(self):
        """A redacted attack keeps its local target, without exposing the name or calculation."""
        self.incoming(12, 2, calculation(), visible=False)
        self.api['VisibleDefenseRule'] = lambda *_: self.fail('queried a hidden source')
        result = self.fx.drain()[-1]
        self.assertEqual((0, 'unseen_attack', 'unclassified', 2),
                         (result['source'], result['ability'], result['defense_test'], result['hunker_roster']))

    def test_activation_and_wrong_template(self):
        """Adjacent fire transition is independent of mismatched ability ownership."""
        self.assertIn('burning_before=True|burning_after=False', self.api['HunkerActivationFields'](2, 10, 11))
        ctx = self.incoming(12, 2, calculation())
        self.assertEqual('possible', self.api['VisibleDefenseRule'](ctx, 12, False))
        ctx.InputContext.AbilityRef = native.ref(777)
        self.assertEqual('unclassified', self.api['VisibleDefenseRule'](ctx, 12, False))
        self.assertEqual('|hunker_frame=unknown',
                         self.api['HunkerResultFields'](ctx, 'visible_enemy', 2, -1, 12, False))

    def test_area_target_missing_result_and_dead_target(self):
        """Never convert incomplete multi-target output or an action against a corpse to an attack."""
        self.history.put(12, native.NativeContext('other'), (member(3, hp=0),))
        ctx = self.incoming(13, 3, calculation(), extra=(2,))
        ctx.ResultContext.MultiTargetHitResults.Length = 0
        frame = self.fx.drain()[-1]
        self.assertIs(False, frame['squad_target'])
        self.assertIs(True, frame['incomplete_targets'])
        self.assertNotIn('defense_test', frame)

    def test_recorder_to_cli_zip(self):
        """Observe fire, a miss and an area action, then exclude a post-expiry hit on another soldier."""
        attack = self.incoming(12, 2, calculation())
        attack.ResultContext.HitResult = 'eHit_Miss'
        self.incoming(13, 0, calculation('DeadEye'), extra=(2, 3), changed=(member(2),))
        self.incoming(14, 3, calculation())
        self.fx.drain()
        self.api['Emit']('phase', '|phase=decision|turn=5|history=15|history_drained=15')
        with tempfile.TemporaryDirectory() as folder:
            bundle = Path(folder) / 'fixture.zip'
            output = Path(folder) / 'report.json'
            with zipfile.ZipFile(bundle, 'w') as archive:
                archive.writestr('Logs/Launch.log', '\n'.join(self.fx.logs))
            result = subprocess.run([sys.executable, str(TOOL), str(bundle), '--json', str(output)],
                                    capture_output=True, text=True, check=True)
            data = json.loads(output.read_text())['sessions'][0]['hunker_down']
        self.assertIn('Hunker Down   orders=1', result.stdout)
        self.assertIn('possible=1 bypass=1 unknown=0 fire=extinguished', result.stdout)
        order, = data['orders']
        self.assertEqual(('multiple', 2, 1, 2, {'3': 1}, 14), (order['status'], order['observed_self'],
                         order['observed_partner'], order['observed_actions'], order['by_partner'],
                         order['inactive_before']))
        self.assertEqual([12, 13], [row['history'] for row in order['attacks']])
        self.assertEqual({'bypass': 1}, order['partner_target_rules'])
        self.assertEqual(80, order['attacks'][0]['targets'][0]['chance'])
        self.assertIsNone(order['attacks'][1]['targets'][0]['chance'])

@unittest.skipUnless(os.environ.get("APX_SDK_SOURCE_ROOT"), "requires private WOTC SDK")
class NativeStanceContracts(unittest.TestCase):
    """Check assumptions used by the observer against the installed SDK."""

    def test_effect_lifetime_stats_and_fire_removal(self):
        """Check the real stance, its two stats, expiration rule and fire removal."""
        sdk = Path(os.environ["APX_SDK_SOURCE_ROOT"]) / "XComGame" / "Classes"
        source = (sdk / "X2Ability_DefaultAbilitySet.uc").read_text(encoding="cp1252")
        body = function_body(source, "AddHunkerDownAbility")
        for token in ("eGameRule_PlayerTurnBegin", "eStat_Defense", "eStat_Dodge",
                      "EffectNamesToRemove.AddItem", "BurningName", "EffectName = 'HunkerDown'"):
            self.assertIn(token, body)
        unit = (sdk / "XComGameState_Unit.uc").read_text(encoding="cp1252")
        self.assertIn("IsUnitAffectedByEffectName('HunkerDown')", function_body(unit, "IsHunkeredDown"))

    def test_hit_calculation_paths(self):
        """Check direct, indirect, guaranteed and stat-contest paths independently."""
        sdk = Path(os.environ["APX_SDK_SOURCE_ROOT"]) / "XComGame" / "Classes"
        aim = (sdk / "X2AbilityToHitCalc_StandardAim.uc").read_text(encoding="cp1252")
        for token in ("bOnlyMultiHitWithSuccess", "bMultiTargetOnly", "bGuaranteedHit", "bIndirectFire",
                      "GetCurrentStat(eStat_Defense)", "GetCurrentStat(eStat_Dodge)", "UnitState.IsConcealed()",
                      "SourceWeapon.CanWeaponBeDodged()", "TargetState.CanDodge(UnitState, kAbility)",
                      "UnitState.CheckSpecialGuaranteedHit(", "VisibilityMgr.GetVisibilityInfo("):
            self.assertIn(token, aim)
        modifier = function_body(aim, "AddModifier")
        self.assertIn("bGuaranteedHit || m_ShotBreakdown.SpecialGuaranteedHit != ''", modifier)
        self.assertIn("ModType != eHit_Crit", modifier)
        item = (sdk / "XComGameState_Item.uc").read_text(encoding="cp1252")
        self.assertIn("bCanBeDodged", function_body(item, "CanWeaponBeDodged"))
        unit = (sdk / "XComGameState_Unit.uc").read_text(encoding="cp1252")
        self.assertIn("Effect.AllowDodge(", function_body(unit, "CanDodge"))
        base = (sdk / "X2AbilityToHitCalc_StatCheck.uc").read_text(encoding="cp1252")
        self.assertIn("GetDefendValue(kAbility, kTarget.AdditionalTargets[MultiTargetIndex])", base)
        contest = (sdk / "X2AbilityToHitCalc_StatCheck_UnitVsUnit.uc").read_text(encoding="cp1252")
        self.assertIn("GetCurrentStat(DefenderStat)", function_body(contest, "GetDefendValue"))
