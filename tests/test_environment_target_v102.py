"""#388. Test environmental target discovery on an unchanged native action list."""
from copy import deepcopy
import os
from pathlib import Path
import re
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch
import unittest

import test_target_alternative_v95 as alt
from test_live_unit_stats import CLASSES, UCArray, translate_body
from test_recorder_terminal_limit_v52 import uc_concat
from test_revealed_shooter_tactics_e2e_v45 import run_synthetic_bundle
from test_ui_gating import function_body

SOURCE = CLASSES / "APX_EnvironmentTarget.uc"


def object_list():
    """One visible object in slot zero and three hostiles. Change only the objective predicate."""
    case = alt.TargetEvidence()
    case.setUp()
    case.install_objective()
    f = case.fx
    f.env["ScoreObjectiveAttack"].__globals__["IsTransmitterRelay"] = lambda _: False
    f.objects[90].Health = 1
    f.objects[90].GetVisualizer = Mock()
    for identity in (10, 12):
        slot = deepcopy(f.targets[1])
        slot.PrimaryTarget.ObjectID = identity
        f.targets.append(slot)
        if identity == 12:
            f.objects[12] = deepcopy(f.enemy)
            f.objects[12].ObjectID = 12
            f.visible.append(alt.attacks.ref(12))
        f.preview[identity] = (1, 1, 0, 50, 0)
    return case


class ExistingGateTests(unittest.TestCase):
    """Keep the original objective path and winner stable in this diagnostic change."""

    def test_native_list_does_not_imply_objective_eligibility(self):
        """A non-objective is rejected even when the game presents it in slot zero."""
        f = object_list().fx
        for objective in (False, True):
            with self.subTest(objective=objective):
                f.env["Helpers"].IsObjectiveTarget = Mock(return_value=objective)
                score, _ = f.env["ScoreObjectiveAttack"](f.attacker, f.ability, f.targets[0],
                                                         f.visible, f.attacker.TileLocation)
                ok, action, index, _ = f.choose()
                self.assertTrue(ok)
                self.assertEqual([90, 11, 10, 12], [t.PrimaryTarget.ObjectID for t in action.AvailableTargets])
                self.assertEqual(193 if objective else -10000, score)
                self.assertEqual(90 if objective else 11, action.AvailableTargets[index].PrimaryTarget.ObjectID)
                f.objects[90].GetVisualizer.assert_not_called()

    def test_observer_runs_before_combat_selection(self):
        """The observer must see even native offers discarded by objective scoring."""
        make = function_body(alt.CONTROLLER, "MakeDecision")
        probe = "MissionRecorder.ObserveEnvironmentTargets(UnitState, FocusHistoryIndex);"
        self.assertEqual(1, make.count(probe))
        self.assertLess(make.index(probe), make.index("class'APX_CombatPlanner'.static.ChooseAction("))
        self.assertTrue(SOURCE.is_file())


def reset(info):
    """Simulate UC's zero-initialized Empty forecast and value assignment to an out struct."""
    info.__dict__.clear()
    vars(info).update(SourceID=0, ObjectID=0, bEligible=False, bHasBounds=False,
                      Radius=0.0, UnitDamage=0.0, Shred=0.0)


def bind(env):
    """Execute the UC methods. Adapt native out values, zero initialization and string joins."""
    cover = (CLASSES / 'APX_ExplosiveCoverKnowledge.uc').read_text(encoding='utf-8-sig')
    source = SOURCE.read_text(encoding='utf-8-sig')
    specs = [
        (cover, 'ReadyExplosionPlayerID', 'Observer,History'),
        (cover, 'FutureBlastStillPossible', 'Health,bDestroyed,bDead,bDestructionStarted'),
        (source, 'ReadHit', 'Ability,Target,Info'),
        (source, 'ReadEvents', 'Events,bOnDamage,Info'),
        (source, 'ForecastTransition', 'Prop,Info'),
        (source, 'Inspect', 'Soldier,Action,AbilityID,Slot,ExpectedID,Info'),
        (source, 'Describe', 'Info,Reason,HistoryIndex'),
        (source, 'Scan', 'Soldier,HistoryIndex,Pending'),
        (alt.RECORDER, 'ObserveEnvironmentTargets', 'Soldier,HistoryIndex'),
        (alt.RECORDER, 'FlushEnvironmentTargets', '')]
    for code, name, args in specs:
        body = function_body(code, name)
        body = re.sub(r"class'(?:APX_ExplosiveCoverKnowledge|APX_EnvironmentTarget)'\.static\.", '', body)
        body = re.sub(r"class'(\w+)'\.static\.", r'\1.', body)
        body = body.replace("class'XComGameState_ObjectiveInfo'", "'objective_info'")
        body = body.replace("class'XComDestructibleActor'.const.DestructibleActorDamagedThreshold", 'Threshold')
        body = body.replace('Info = Empty;', 'Reset(Info);')
        body = body.replace('local X2Effect_ApplyWeaponDamage DirectDamage;', 'DirectDamage = none;')
        body = body.replace('local string Found;', 'Found = "";')
        body = body.replace('local EnvironmentForecast Info;', 'Info = Forecast(); Checked = 0;')
        body = body.replace('local GameRulesCache_Unit Cache;', 'Cache = NewCache();')
        body = body.replace('Info.HitChance = Clamp(Ability.GetShotBreakdown(Target, Breakdown), 0, 100);',
                            'Raw, Breakdown = Ability.GetShotBreakdown(Target); Info.HitChance = Clamp(Raw, 0, 100);')
        body = body.replace('DirectDamage.GetDamagePreview(Target.PrimaryTarget, Ability, true, Low, High, AllowsShield);',
                            'Low, High, AllowsShield = DirectDamage.GetDamagePreview(Target.PrimaryTarget, Ability, true);')
        body = body.replace('Radial.GetBlastExtents(MinTile, MaxTile);', 'MinTile, MaxTile = Radial.GetBlastExtents();')
        body = re.sub(r'for \((\w+) = 0; \1 < ([\w.]+); \+\+\1\)', r'for \1 in range(\2)', body)
        body = re.sub(r'Fields (\$?=) ([^;]+);', lambda m:
                      'Fields ' + ('+= ' if m[1] == '$=' else '= ') + uc_concat(m[2]) + ';', body)
        body = re.sub(r'Pending.AddItem\(("\|history="[^;]+)\);',
                      lambda m: 'Pending.AddItem(' + uc_concat(m[1]) + ');', body)
        translated = translate_body(body).replace('"None"', '"none"')
        exec(compile(f'def {name}({args}):\n    global PendingEnvironmentChoice\n' + translated, name, 'exec'), env)
    return env


def event(action, turns=0, time=0.0):
    """A declaration on the current instance, distinct from an activated event."""
    return NS(Action=action, Turns=turns, Time=time)


def tile(x=4, y=5, z=1):
    """Create a synthetic native tile with integer coordinates."""
    return NS(X=x, Y=y, Z=z)


class EnvironmentalTargetTests(unittest.TestCase):
    """Exercise one current native cache, preview, transitions and report with controlled game boundaries."""

    def setUp(self):
        """Model a locally owned soldier, a visible object and the current action cache."""
        self.case = object_list()
        f = self.case.fx
        self.f = f
        self.obj = f.objects[90]
        self.obj.TileLocation = tile()
        self.radial = NS(bEnabled=True, bActivated=False, DamageTypeName="Explosion", DamageTileRadius=3.5, UnitDamage=5.0,
                         ArmorShred=1.0, AffectFragileOnly=False,
                         GetBlastExtents=Mock(return_value=(tile(1, 2, 0), tile(7, 8, 2))))
        self.delay = NS(bEnabled=True, bActivated=False, NumTurns=2)
        self.state = '_Pristine'
        self.prop = NS(Health=1, TotalHealth=1, ObjectID=90, bDeleteMe=False, bDamaged=False,
                       bUsingDefaultEffects=False,
                       IsInState=lambda kind: kind == self.state, IsTargetable=lambda: True,
                       Toughness=NS(bInvincible=False, bFragile=False), DamagedEvents=UCArray(),
                       AnnihilatedEvents=UCArray(), DestroyedEvents=UCArray([event(self.radial)]))
        self.obj.GetVisualizer.return_value = self.prop
        self.gate = f.env['Helpers']
        self.gate.IsObjectiveTarget = Mock(return_value=False)
        self.hit = f.hit
        self.hit.TargetConditions = UCArray()
        self.hit.GetDamagePreview = Mock(return_value=(NS(Damage=2), NS(Damage=4), 1))
        f.ability.bRemoved = False
        f.ability.GetShotBreakdown = self.shot
        f.history.GetGameStateComponentForObjectID = Mock(return_value=None)
        self.cache = NS(UnitObjectRef=alt.attacks.ref(1), LastUpdateHistoryIndex=f.index, AvailableActions=f.actions)
        f.rules.GetGameRulesCache_Unit = Mock(return_value=True)
        self.pending = UCArray()
        self.rows = []
        self.info = NS()
        self.action = f.actions[0]
        self.env = bind(dict(Threshold=0.75, eTeam_XCom="XCom", eHit_Graze='graze', eHit_Crit='crit',
                             XCOMHISTORY=f.history, XWORLD=NS(IsTileOutOfRange=lambda _: False), TACTICALRULES=f.rules,
                             XComGameState_Ability=lambda v: v if v is f.ability else None,
                             XComGameState_Destructible=lambda v: v if v is self.obj else None,
                             XComDestructibleActor=lambda v: v, X2AbilityToHitCalc_StandardAim=lambda v: v,
                             XComDestructibleActor_Action_RadialDamage=lambda v: v if hasattr(v, 'UnitDamage') else None,
                             XComDestructibleActor_Action_DamageOverTime=lambda v: v if hasattr(v, 'NumTurns') else None,
                             X2Effect_ApplyWeaponDamage=lambda v: v if v is self.hit else None,
                             X2TacticalVisibilityHelpers=self.case.visible, Helpers=self.gate,
                             Reset=reset, Forecast=NS, NewCache=lambda: self.cache, Max=max,
                             Clamp=lambda n, lo, hi: min(hi, max(lo, n)), Join=lambda *a: ''.join(map(str, a)),
                             OwnerPlayerID=1, PendingEnvironmentChoice="", PendingEnvironmentTargets=self.pending, DetailLimit=lambda: 100, Sequence=7,
                             LastObservedMissionHistory=f.index, IsRecordingMission=Mock(return_value=True), Emit=self.emit))

    def shot(self, target):
        """Expose a single native hit table without resolving the shot."""
        chance, table = self.f.shot_preview(target)
        table.bIsMultiShot = False
        return chance, table

    def emit(self, name, fields):
        """Collect the recorder payload with its decision number."""
        self.env['Sequence'] += 1
        self.rows.append((1, name + fields))

    def inspect(self, slot=0, expected=90, ability=120):
        """Run one slot check and leave the full result in self.info."""
        reason = self.env['Inspect'](self.f.attacker, self.action, ability, slot, expected, self.info)
        return self.info.Timing, reason

    def scan(self):
        """Run the recorder entry point at the current decision frame."""
        self.env['ObserveEnvironmentTargets'](self.f.attacker, 42)

    def hp(self, current, total):
        """Synchronize game state and actor HP for a settled frame."""
        self.prop.Health = self.obj.Health = current
        self.prop.TotalHealth = total

    def damage(self, low, high):
        """Set the preview on the direct effect only."""
        self.hit.GetDamagePreview.return_value = NS(Damage=low), NS(Damage=high), 1

    def test_native_slot_is_read_without_scoring_or_replacing_the_order(self):
        """Reuse the actual objective scorer with the same four native slots before and after the probe."""
        baseline = self.f.choose()
        self.assertTrue(baseline[0])
        self.assertEqual(120, baseline[1].AbilityObjectRef.ObjectID)
        self.obj.GetVisualizer.assert_not_called()
        self.scan()
        self.assertEqual(1, len(self.pending))
        self.assertEqual(baseline, self.f.choose())
        self.assertEqual(11, self.action.AvailableTargets[baseline[2]].PrimaryTarget.ObjectID)
        self.assertEqual([], self.rows)
        self.env['FlushEnvironmentTargets']()
        self.env['FlushEnvironmentTargets']()
        self.assertEqual(1, len(self.rows))
        self.assertIn('|timing=immediate|', self.rows[0][1])
        self.assertEqual([], self.pending)

    def test_nonzero_slot_survives_submission_and_cli(self):
        """Keep the original slot, HP and direct forecast even if the actor changes before output."""
        f = self.f
        f.targets[0], f.targets[2] = f.targets[2], f.targets[0]
        f.ability.GetMyTemplateName = lambda: "CustomTemplate"
        f.ability.GetDamagePreview = Mock(side_effect=AssertionError("UI replacement"))
        f.miss.GetDamagePreview = Mock(side_effect=AssertionError("miss only"))
        self.hp(8, 8)
        self.prop.DamagedEvents.append(event(self.delay))
        self.scan()
        self.hit.GetDamagePreview.assert_called_once_with(f.targets[2].PrimaryTarget, f.ability, True)
        self.hp(0, 8)
        f.targets.reverse()
        self.env['FlushEnvironmentTargets']()
        report = run_synthetic_bundle(("offer", [
            (0, "start|mission=Test|history=42|revision=mission-report-v102"),
            (1, "decision|turn=1|history=42"),
            (1, "chosen|kind=action|accepted=True|unit=1|ability=CustomTemplate|target=11"),
            *self.rows, (1, "end|history=50|history_pending=0|reason=tactical_game_ended|outcome=win")]))
        self.assertEqual([], report["malformed_records"])
        records = report["sessions"][0]["records"]
        chosen, = [r for r in records if r["event"] == "chosen"]
        self.assertEqual(11, chosen["target"])
        row, = [r for r in records if r["event"] == "environment_target"]
        expected = dict(history=42, unit=1, ability_id=120, target_index=2, object_id=90, eligible=True,
                        hp=8, total_hp=8, damage_threshold=2, damage_min=2, damage_max=4, hit_chance=100,
                        timing="delayed", delay_turns=2, branch="damaged_then_destroyed", reason="damage_timer",
                        radius_tiles=3.5, unit_damage=5.0, shred=1.0, min_x=1, min_y=2, min_z=0, max_x=7,
                        max_y=8, max_z=2)
        self.assertEqual(expected, {k: row[k] for k in expected})

    def test_original_slot_and_ability_are_required(self):
        """Do not search for a replacement target or a substitute action."""
        for slot, identity, reason in ((-1, 90, "missing_slot"), (4, 90, "missing_slot"),
                                       (0, 0, "missing_slot"), (1, 90, "changed_slot"), (1, 11, "object_unavailable")):
            with self.subTest(slot=slot, identity=identity):
                self.assertEqual(("uncertain", reason), self.inspect(slot, identity))
                self.assertEqual(0, self.info.ObjectID)
        self.assertEqual("action_unavailable", self.inspect(ability=121)[1])
        self.f.targets.reverse()
        self.assertEqual("changed_slot", self.inspect()[1])
        self.f.targets.pop()
        self.scan()
        self.assertEqual([], self.pending)
        self.obj.GetVisualizer.assert_not_called()
        self.hit.GetDamagePreview.assert_not_called()

    def test_reject_stale_owner_action_and_hidden_objects(self):
        """Reject a private identity before reading the visualizer or preview."""
        f = self.f
        for target, key, value, reason in (
                (f.attacker, "bRemovedFromPlay", True, "invalid_owner"),
                (f.attacker, "IsAbleToAct", lambda: False, "invalid_owner"),
                (self.action, "bInputTriggered", False, "action_unavailable"),
                (self.action, "bFreeAim", True, "action_unavailable"),
                (self.action, "AvailableCode", "AA_NoAmmo", "action_unavailable"),
                (f.ability, "OwnerStateObject", alt.attacks.ref(7), "wrong_ability_owner"),
                (f.ability, "bRemoved", True, "wrong_ability_owner"),
                (self.obj, "ObjectID", 80, "object_unavailable"),
                (self.obj, "bRemoved", True, "object_unavailable"),
                (self.case.visible, "CanXComSquadSeeTarget", Mock(return_value=False), "not_visible")):
            with self.subTest(key=key, reason=reason), patch.object(target, key, value):
                self.assertEqual(("uncertain", reason), self.inspect())
                self.assertFalse(self.info.bEligible)
                self.assertEqual(0, self.info.ObjectID)
        self.case.visible.CanXComSquadSeeTarget.return_value = False
        self.scan()
        self.assertIn("|object_id=0|eligible=False|timing=uncertain|reason=not_visible", self.pending[0])
        self.assertNotIn("|hp=", self.pending[0])
        self.obj.GetVisualizer.assert_not_called()
        self.hit.GetDamagePreview.assert_not_called()

    def test_objective_and_destroyed_or_unsettled_actor(self):
        """Keep the mission gate independent and never forecast a stale actor."""
        for target, key, value, reason in (
                (self.gate, "IsObjectiveTarget", Mock(return_value=True), "mission_objective"),
                (self.f.history, "GetGameStateComponentForObjectID", Mock(return_value=NS()), "mission_objective"),
                (self.obj, "Health", 0, "destroyed"),
                (self.obj, "Health", -1, "not_targetable"),
                (self.obj, "IsTargetable", lambda _: False, "not_targetable"),
                (self.f.attacker, "TargetIsEnemy", lambda _: False, "not_targetable"),
                (self.prop, "ObjectID", 91, "invalid_actor"),
                (self.prop, "bDeleteMe", True, "invalid_actor"),
                (self.prop.Toughness, "bInvincible", True, "invalid_actor"),
                (self.prop, "Health", 2, "state_unsettled"),
                (self, "state", "_Damaged", "state_unsettled"),
                (self, "state", "_DestructionStarted", "destroyed"),
                (self, "state", "_Destroyed", "destroyed"),
                (self, "state", "Dead", "destroyed")):
            with self.subTest(key=key, reason=reason), patch.object(target, key, value):
                self.assertEqual(("uncertain", reason), self.inspect())
                self.assertFalse(self.info.bEligible)
        self.hit.GetDamagePreview.assert_not_called()

    def test_thresholds_distinguish_partial_damage_from_destruction(self):
        """Check both damage thresholds including fractional HP and fragile actors."""
        self.hp(8, 8)
        self.prop.DamagedEvents.append(event(self.delay))
        for low, high, timing, reason in (
                (1, 1, "none", "below_threshold"), (1, 3, "uncertain", "partial_damage"),
                (2, 4, "delayed", "damage_timer"), (7, 9, "uncertain", "partial_destruction"),
                (8, 10, "immediate", "on_transition"), (4, 3, "uncertain", "invalid_damage_range"),
                (0, 0, "uncertain", "invalid_damage_range"), (-1, 3, "uncertain", "invalid_damage_range")):
            self.damage(low, high)
            with self.subTest(low=low, high=high):
                self.assertEqual((timing, reason), self.inspect())
                self.assertEqual(2, self.info.DamageThreshold)
                if timing in ("none", "immediate"):
                    self.assertLessEqual(self.info.DelayTurns, 0)
        self.hp(9, 9)
        self.damage(2, 2)
        self.assertEqual(("none", "below_threshold"), self.inspect())
        self.assertEqual(3, self.info.DamageThreshold)
        self.prop.Toughness.bFragile = True
        self.assertEqual(("delayed", "damage_timer"), self.inspect())
        self.assertEqual(1, self.info.DamageThreshold)

    def test_pristine_override_and_existing_countdown(self):
        """Do not reward an old timer or an event list skipped by the SDK."""
        self.prop.AnnihilatedEvents.append(event(None))
        self.prop.DamagedEvents.append(event(self.delay))
        self.assertEqual(("none", "no_radial"), self.inspect())
        self.assertEqual("annihilated", self.info.Branch)
        self.prop.bDamaged, self.state = True, "_Damaged"
        self.assertEqual(("immediate", "on_transition"), self.inspect())
        self.assertEqual("destroyed", self.info.Branch)
        self.hp(5, 8)
        self.assertEqual(("none", "already_damaged"), self.inspect())
        self.assertFalse(self.info.bHasBounds)
        self.assertEqual(-1, self.info.DelayTurns)

    def test_event_selection_and_unverified_area(self):
        """Accept only a single enabled effect with a verifiable time and area."""
        self.hp(8, 8)
        events = self.prop.DamagedEvents
        events.append(event(self.radial, time=0.6))
        self.assertEqual(("immediate", "on_transition"), self.inspect())
        self.assertEqual((0, 0.6, "damaged"), (self.info.DelayTurns, self.info.EventTime, self.info.Branch))
        for target, key, value, reason in (
                (self.radial, "bActivated", True, "event_state_unknown"),
                (events[0], "Turns", 1, "event_state_unknown"),
                (self.radial, "AffectFragileOnly", True, "unverified_area"),
                (self.radial, "DamageTileRadius", 0, "unverified_area"),
                (self.radial, "UnitDamage", 0, "unverified_area"),
                (self.radial, "GetBlastExtents", Mock(return_value=(tile(4), tile(1))), "invalid_extents")):
            with self.subTest(key=key), patch.object(target, key, value):
                self.assertEqual(("uncertain", reason), self.inspect())
                self.assertFalse(self.info.bHasBounds)
        self.radial.bEnabled = False
        self.assertEqual(("none", "no_radial"), self.inspect())
        self.radial.bEnabled = True
        events.append(event(self.delay))
        self.assertEqual(("uncertain", "multiple_events"), self.inspect())
        events.pop(0)
        self.delay.NumTurns = 0
        self.assertEqual(("uncertain", "invalid_delay"), self.inspect())
        events.extend([event(None)] * 64)
        self.assertEqual(("uncertain", "event_limit"), self.inspect())

    def test_nonstandard_previews_remain_uncertain(self):
        """Avoid assigning certainty to extra effects and alternate hit outcomes."""
        for target, key, value, reason in (
                (self.f.targets[0], "AdditionalTargets", UCArray([alt.attacks.ref(11)]), "unsupported_targeting"),
                (self.f.tpl, "DamagePreviewFn", object(), "unsupported_preview"),
                (self.prop, "bUsingDefaultEffects", True, "fallback_events"),
                (self.hit, "TargetConditions", UCArray([NS()]), "conditional_or_multiple"),
                (self.hit, "ApplyChance", 50, "conditional_or_multiple"),
                (self.hit, "bApplyOnHit", False, "no_direct_preview"),
                (self.f.tpl, "AbilityTargetEffects", UCArray([self.hit] * 2), "conditional_or_multiple"),
                (self.f.tpl, "AbilityTargetEffects", UCArray([self.hit] * 33), "unsupported_preview")):
            with self.subTest(key=key), patch.object(target, key, value):
                self.assertEqual(("uncertain", reason), self.inspect())
                self.assertTrue(self.info.bEligible)
                self.assertFalse(self.info.bHasBounds)
        self.hit.GetDamagePreview.assert_not_called()
        for chance, multi, crit, graze, reason in (
                (0, False, 0, 0, "unverified_hit"), (90, True, 0, 0, "unverified_hit"),
                (75, False, 5, 0, "additional_hit_outcomes"), (75, False, 0, 5, "additional_hit_outcomes")):
            table = NS(bIsMultiShot=multi, ResultTable={"graze": graze, "crit": crit})
            self.f.ability.GetShotBreakdown = lambda _: (chance, table)
            with self.subTest(chance=chance, multi=multi, crit=crit):
                self.assertEqual(("uncertain", reason), self.inspect())
                self.assertEqual(chance, self.info.HitChance)

    def test_stale_cache_history_and_recording_boundary(self):
        """Discard mismatched and interrupted observations."""
        for target, key, value in ((self.cache, "LastUpdateHistoryIndex", 41),
                                   (self.cache, "UnitObjectRef", alt.attacks.ref(2)),
                                   (self.f, "index", 43)):
            with self.subTest(key=key), patch.object(target, key, value):
                self.scan()
                self.assertEqual([], self.pending)
        for key in ("OwnerPlayerID", "LastObservedMissionHistory"):
            with self.subTest(key=key), patch.dict(self.env, {key: 99}):
                self.scan()
                self.assertEqual([], self.pending)
        self.f.rules.GetGameRulesCache_Unit.return_value = False
        self.scan()
        self.assertEqual([], self.pending)
        self.f.rules.GetGameRulesCache_Unit.return_value = True
        self.hit.GetDamagePreview.assert_not_called()
        self.scan()
        self.assertEqual(1, len(self.pending))

        def change_history(slot):
            self.f.index += 1
            return self.shot(slot)

        self.f.ability.GetShotBreakdown = change_history
        self.scan()
        self.assertEqual([], self.pending)
        self.f.index = 42
        self.f.ability.GetShotBreakdown = self.shot
        self.scan()
        self.assertEqual(1, len(self.pending))
        self.env["IsRecordingMission"].return_value = False
        self.env["FlushEnvironmentTargets"]()
        self.assertEqual(([], []), (self.pending, self.rows))

    def test_offer_and_record_budgets(self):
        """Bound traversal and leave the last ordinary slot for the recorder."""
        self.f.targets[:] = [self.f.targets[1]] * 256 + [self.f.targets[0]]
        self.scan()
        self.assertEqual(["|history=42|unit=1|reason=slot_limit"], self.pending)
        self.hit.GetDamagePreview.assert_not_called()
        self.pending.clear()
        self.f.targets[:] = [self.f.targets[-1]] * 20
        self.scan()
        self.scan()
        self.assertEqual(16, len(self.pending))
        self.assertEqual(16, self.hit.GetDamagePreview.call_count)
        self.env["Sequence"] = 98
        self.env["FlushEnvironmentTargets"]()
        self.assertEqual(1, len(self.rows))
        self.assertEqual([], self.pending)
        self.scan()
        self.assertEqual([], self.pending)


@unittest.skipUnless(os.environ.get("APX_SDK_SOURCE_ROOT"), "requires private WOTC SDK")
class SdkContracts(unittest.TestCase):
    """Check assumptions against local sources without redistributing any of them."""

    def source(self, name):
        """Read one SDK class from the explicitly provided local tree."""
        path = Path(os.environ["APX_SDK_SOURCE_ROOT"]) / "XComGame" / "Classes" / (name + ".uc")
        return path.read_text(encoding="cp1252")

    def test_cache_identity_and_primary_preview_before_ui_replacement(self):
        """Pin the cache identity and the two distinct preview layers in the SDK."""
        cache = function_body(self.source("X2TacticalGameRuleset"), "GetGameRulesCache_Unit")
        self.assertIn("OutCacheData.UnitObjectRef = kUnit.GetReference()", cache)
        self.assertIn("OutCacheData.LastUpdateHistoryIndex = CurrentHistoryIndex", cache)
        preview = function_body(self.source("XComGameState_Ability"), "NormalDamagePreview")
        self.assertLess(preview.index("TargetEffects[i].GetDamagePreview("),
                        preview.index("MinDamagePreview.Damage >= DestructibleState.Health"))
        self.assertLess(preview.index("MinDamagePreview.Damage >= DestructibleState.Health"),
                        preview.index("DestructibleState.GetDestroyedDamagePreview()"))
        standard = function_body(self.source("X2Ability_WeaponCommon"), "Add_StandardShot")
        self.assertIn("Template.AddTargetEffect(class'X2Ability_GrenadierAbilitySet'.static.ShredderDamageEffect()", standard)
        self.assertIn("extends X2Effect_ApplyWeaponDamage", self.source("X2Effect_Shredder"))

    def test_current_hp_and_delayed_transition(self):
        """Verify the state transitions and turn counter used by the forecast."""
        actor = self.source("XComDestructibleActor")
        self.assertIn("class'XComDestructibleActor'.static.GetNewHealth", self.source("XComGameState_Destructible"))
        self.assertIn("NewHealth -= DamageAmount", function_body(actor, "GetNewHealth"))
        self.assertIn("const DestructibleActorDamagedThreshold = 0.75", actor)
        self.assertIn("Health <= (TotalHealth * DestructibleActorDamagedThreshold)", actor)
        self.assertIn("bDamaged || AnnihilatedEvents.Length <= 0", actor)
        delay = self.source("XComDestructibleActor_Action_DamageOverTime")
        self.assertIn("NewEffect.iTurnsRemaining = NumTurns", delay)
        self.assertIn("eGameRule_PlayerTurnBegin", delay)
        self.assertIn("kNewEffectState.iTurnsRemaining == 0", self.source("X2Effect_DelayedDestruction"))
