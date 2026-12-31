"""#372 — execute the production attack scan, order binding and recorder on native doubles.

The UC adapters compile only the statements exercised here. No game, RNG, path
prediction outside the existing melee fixture or private logs are required.
"""
from decision_flow import decision_flow
from copy import deepcopy
import re
from types import FunctionType, SimpleNamespace as NS
import unittest
from unittest.mock import Mock

import test_bind_release_attack as attacks
import test_ready_explosion_attack_selection as melee
from test_live_unit_stats import UCArray
from test_mission_log import LOG, record
from test_routine_contact_budget_v55 import compile_fragment
from test_ui_gating import CLASSES, function_body

SOURCE = (CLASSES / "APX_TargetAlternative.uc").read_text(encoding="utf-8-sig")
CONTROLLER = (CLASSES / "APX_Controller.uc").read_text(encoding="utf-8-sig")
RECORDER = (CLASSES / "APX_MissionRecorder.uc").read_text(encoding="utf-8-sig")


def slot():
    """UnrealScript zero-initializes an unassigned local struct."""
    return NS(AbilityID=0, Gate="", Value=0.0, bMoved=False, Target=None, BindMissChance=0, ShotItem=0, ShotFields="")


def bind_review(fixture, visible):
    """Compile each real review method with shared fields and native value-copy semantics."""
    review = NS(Sources=UCArray(), NewOffer=NS, FMin=min, FMax=max, InStr=lambda s, x: s.find(x), SelectedAbility=0, Rows=UCArray(), bIncomplete=False, NewSlot=slot,
                UCArray=UCArray, string=str, INDEX_NONE=-1, Copy=deepcopy, XComGameState_Ability=lambda obj: obj,
                Repl=lambda value, old, new: value.replace(old, new),
                XCOMHISTORY=fixture.history, XComGameState_Unit=fixture.env["XComGameState_Unit"],
                XComGameState_Destructible=fixture.env["XComGameState_Destructible"],
                APX_CombatPlanner=NS(**fixture.env), X2TacticalVisibilityHelpers=visible,
                Helpers=NS(IsObjectiveTarget=lambda oid: oid == 90),
                ReadVisible=lambda _: UCArray(fixture.visible))
    defaults = {"RememberSource": "Offer=NewOffer();", "SourceFirst": "NoPath=UCArray();", "Reject": "Row=NewSlot();", "NoteAttackScore": "Row=NewSlot();",
                "ReadPreview": "Match=NewSlot();",
                "CompareSlots": 'Seen=0; Winner=NewSlot(); Other=NewSlot(); OtherType="";'}
    fields = "SelectedUnit,SelectedAbility,SelectedSlot,SelectedTarget,SelectedCount,SelectedScore,bIncomplete,FirstActor,FirstAction,FirstSlot,FirstScore"
    env = vars(review)
    for name, params in re.findall(r"\bfunction\s+(?:\w+\s+)?(\w+)\s*\(([^)]*)\)\s*\{", SOURCE):
        args = ",".join(param.split()[-1] for param in params.split(","))
        if name == "NoteAttackScore":
            args = args.replace("BindMissChance,DirectShots,Lethal", "BindMissChance=0,DirectShots=None,Lethal=0")
        body = function_body(SOURCE, name)
        if name == "RedirectCredit":
            body = body.replace("for (Index = 0; Index < Shot.AvailableTargets.Length; ++Index)",
                                "for Index in range(Shot.AvailableTargets.Length)")
            body = body.replace("class'APX_CombatPlanner'.static.GetKnownSourceBenefits(Offer.Actor, Enemy, Allies, Zombies, Links);",
                                "Allies,Zombies,Links=ReadLinks(Offer.Actor, Enemy, UCArray());")
            body = re.sub(r'("[az]") \$ (\w+) \$ ","', r'\1 + str(\2) + ","', body)
        if name == "DirectValue":
            # Return the UC out parameter only for callers requesting a rejection reason.
            args = args.replace("Rejection", "Rejection=None")
            body = "Requested = Rejection != none;" + re.sub(
                r"return (-1.0|Value);", r"return (\1, (\1, Rejection))[Requested];", body)
        # Reuse the adapter's UC concatenation support for named diagnostic strings.
        body = body.replace("BindFields", "Detail")
        body = re.sub(r"class'(\w+)'\.static\.", r"\1.", body)
        body = re.sub(r"X2TacticalVisibilityHelpers.GetAllVisibleEnemiesForPlayer\(\s*(.*?), VisibleEnemies\);",
                      r"VisibleEnemies=ReadVisible(\1);", body)
        body = body.replace("for (Index = 0; Index < Before.AdditionalTargets.Length; ++Index)",
                            "for Index in range(Before.AdditionalTargets.Length)")
        body = body.replace("Row.Target = Target;", "Row.Target = Copy(Target);")
        # Protect the literal status from the adapter's case-insensitive UC null substitution.
        body = body.replace("|alt_status=none|", '|alt_status=no" $ "ne|')
        fn = compile_fragment(name, args, "global "+fields+";"+defaults.get(name, "")+body, env)
        env[name] = FunctionType(fn.__code__, env, argdefs=fn.__defaults__)
    return review


def controller(fixture, uses):
    """Execute real per-target repeat checks and committed-frame validation."""
    frame = object()
    fixture.history.GetGameStateFromHistory = Mock(return_value=frame)
    env = dict(XCOMHISTORY=fixture.history, bEnabled=True, DetonationCaptureHistory=fixture.history,
               DetonationCaptureFrame=frame, XComGameState_Ability=lambda value: value,
               bSquadOverwatchSafe=True, ActionUses=uses, INDEX_NONE=-1, Max=max, MaxSameActionPerTurn=1)
    body = function_body(CONTROLLER, "CanUseAction").replace(
        "for (Index = 0; Index < ActionUses.Length; ++Index)", "for Index in range(ActionUses.Length)")
    body = re.sub(r"class'(\w+)'\.(?:static|default)\.", r"\1.", body)
    return NS(CanUseAction=compile_fragment("CanUseAction", "UnitState,Action,TargetIndex", body, env),
              IsCurrentAidDecision=compile_fragment("IsCurrentAidDecision", "HistoryIndex",
                                                    function_body(CONTROLLER, "IsCurrentAidDecision"), env))


def recorder(fixture):
    """Bind the real prepare, sanitize and emit sequence. Isolate unrelated base preview fields."""
    def action_fields(unit, kind, action, index, score, review):
        """Keep identity and the final controller score from the supplied order."""
        return (f"|unit={unit.ObjectID}|kind={kind}|target={action.AvailableTargets[index].PrimaryTarget.ObjectID}"
                f"|target_index={index}|score={score}")

    result = NS(PreparedChoiceFields="", Emit=Mock(), ActionFields=action_fields, Chr=chr,
                Repl=lambda text, old, new: text.replace(old, new),
                XCOMHISTORY=fixture.history, XComGameState_Ability=lambda value: value,
                DescribeReloadReserve=lambda *_: "")
    for name, args in (("Safe", "Value"), ("PrepareChosenAction", "UnitState,Action,TargetIndex,Score,TargetFields,Review"),
                       ("ChosenAction", "UnitState,Action,TargetIndex,Score,bAccepted")):
        body = function_body(RECORDER, name).replace("class'APX_CombatPlanner'.static.", "")
        body = body.replace("PreparedChoiceFields $= ", "PreparedChoiceFields += ")
        body = body.replace('Emit("chosen", PreparedChoiceFields $ "|accepted=" $ bAccepted);',
                            'Emit("chosen", PreparedChoiceFields + "|accepted=" + str(bAccepted));')
        body = re.sub(r'PreparedChoiceFields = "\|kind=action\|unit=".*?;', 'PreparedChoiceFields = "missing";',
                      body, flags=re.S)
        fn = compile_fragment(name, args, "global PreparedChoiceFields;"+body, vars(result))
        vars(result)[name] = FunctionType(fn.__code__, vars(result))
    return result


class RecordingContract(unittest.TestCase):
    """Check that the pre-dispatch record owns the decision-time evidence."""

    def test_comparison_is_frozen_only_in_chosen_action(self):
        """Neither ordinary candidates nor the post-dispatch fallback can recalculate it."""
        prepare = function_body(RECORDER, "PrepareChosenAction")
        self.assertIn("PreparedChoiceFields $= TargetFields;", prepare)
        self.assertNotIn("TargetFields", function_body(RECORDER, "CandidateAction"))
        self.assertNotIn("TargetFields", function_body(RECORDER, "ChosenAction"))
        decision = decision_flow(CONTROLLER)
        self.assertEqual(1, decision.count("new(self) class'APX_TargetAlternative'"))
        binding = "TargetReview.BindWinner(BestUnit, BestAction, BestTargetIndex, BestScore)"
        self.assertEqual(5, decision.count(binding))
        order = decision[decision.index("TargetReview.SourceFirst("):decision.index("ConeReview = new")]
        self.assertEqual(1, order.count(binding))
        pair = decision[decision.index("if (PairOpening.Evaluate("):decision.index("PairDetail =")]
        self.assertEqual(1, pair.count(binding))
        for field in ("Unit", "Action", "Slot", "Score"):
            self.assertLess(pair.index("= PairOpening.Selected"+field+";"), pair.index(binding))
        switch = decision[decision.index("if (ConeTeam.Evaluate("):decision.index("TargetReview.Describe(")]
        self.assertEqual(1, switch.count(binding))
        for field in ("Actor", "Action", "Slot", "Value"):
            self.assertLess(switch.index("= ConeTeam.Selected."+field+";"), switch.index(binding))
        self.assertLess(decision.index("TargetReview.Describe("), decision.index("MissionRecorder.PrepareChosenAction("))
        self.assertIn("BestScore, TargetFields, TargetReview);", decision)
        for forbidden in ("GetDamagePreview(", "GetShotBreakdown(", "HasRequiredMeleePath(",
                          "GetGameRulesCache_Unit(", "ActivateAbility(", "ScoreAttack("):
            self.assertNotIn(forbidden, SOURCE)


class TargetEvidence(unittest.TestCase):
    """Exercise ranking, revalidation, freeze, native result and public report parsing."""

    def setUp(self):
        """Prepare two real native slots with different visible unit types."""
        fixture = attacks.BindReleaseTests()
        fixture.setUp()
        fixture.enemy.AppliedEffects.clear()
        fixture.enemy.GetMyTemplateName = lambda: "EnemyA"
        fixture.other.GetMyTemplateName = lambda: "EnemyB"
        self.install(fixture)

    def install(self, fixture):
        """Share history, observations and order limits across all participating components."""
        self.fx = fixture
        self.visible = NS(CanXComSquadSeeTarget=Mock(return_value=True))
        self.uses = UCArray()
        self.driver = controller(fixture, self.uses)
        self.recorder = recorder(fixture)
        self.view = bind_review(fixture, self.visible)
        self.index = fixture.index

    def choose(self, **args):
        """Compare enabled and disabled runs, then bind precisely the selected order."""
        baseline = self.fx.choose(**args)
        result = self.fx.choose(TargetReview=self.view, **args)
        self.assertEqual(baseline, result)
        self.assertTrue(result[0])
        self.order = (self.fx.attacker, *result[1:])
        self.view.BindWinner(*self.order)
        return self.order

    def fields(self, order=None):
        """Run the same final matching call as MakeDecision."""
        return self.view.Describe(self.driver, self.recorder, self.index, *(order or self.order))

    def event(self, accepted=True, after=None):
        """Freeze, allow a history change, submit the result and parse a real APXREC entry."""
        make = decision_flow(CONTROLLER)
        start = make.rindex("if (TargetReview != none)")
        end = make.index(";", make.index("MissionRecorder.PrepareChosenAction(", start)) + 1
        prepare = compile_fragment("Prepare",
            "self,MissionRecorder,FocusHistoryIndex,TargetReview,BestUnit,BestAction,BestTargetIndex,BestScore",
            'TargetFields="";'+make[start:end], {})
        prepare(self.driver, self.recorder, self.index, self.view, *self.order)
        if after:
            after()
        self.recorder.ChosenAction(*self.order, accepted)
        self.recorder.Emit.assert_called_once()
        event, data = self.recorder.Emit.call_args.args
        self.assertEqual("chosen", event)
        return LOG.parse_record(record(1, event, data.lstrip("|")))

    def test_rank_change_and_freeze(self):
        """The old leader becomes second. A changed history after submission cannot rewrite it."""
        _, _, index, score = self.choose()
        self.assertEqual(1, index)
        expected = self.view.Rows[0].Value
        self.assertLess(expected, score)
        row = self.event(False, after=self.fx.visible.clear)
        self.assertEqual((11, 10, 0, "unit", "EnemyA", "lower_score", False),
                         tuple(row[k] for k in ("target", "alt_target", "alt_index", "alt_kind",
                                                "alt_type", "alt_reason", "accepted")))
        self.assertEqual((score, expected), (row["target_score"], row["alt_score"]))

    def test_tie_and_distinct_squad_score(self):
        """Preserve native order and compare scores from the same stage."""
        self.fx.preview[10] = self.fx.preview[11]
        unit, action, index, score = self.choose()
        self.order = unit, action, index, score - 5
        self.view.BindWinner(*self.order)
        row = self.event()
        self.assertEqual((10, 11, "tie_native_order"), (row["target"], row["alt_target"], row["alt_reason"]))
        self.assertEqual(row["target_score"], row["alt_score"])
        self.assertEqual(row["score"] + 5, row["target_score"])

    def test_lost_visibility(self):
        """Revalidate both the alternative and the selected unit before submission."""
        self.choose()
        self.fx.visible.pop(0)
        self.fx.enemy.GetMyTemplateName = Mock(side_effect=AssertionError("hidden type read"))
        row = self.event()
        self.assertEqual(("none", "visibility_or_safety"), (row["alt_status"], row["alt_reason"]))
        self.assertNotIn("alt_target", row)
        self.assertNotIn("EnemyA", self.fields())
        self.fx.visible.clear()
        self.assertEqual("|alt_status=unknown|alt_reason=winner_unavailable", self.fields())

    def test_single_and_duplicate_primary(self):
        """A duplicated native variant is never a different enemy."""
        self.fx.targets.pop()
        self.choose()
        self.assertIn("alt_status=none|alt_reason=single_target", self.fields())
        self.fx.targets.append(deepcopy(self.fx.targets[0]))
        self.view = bind_review(self.fx, self.visible)
        self.choose()
        self.assertIn("alt_status=none|alt_reason=same_primary", self.fields())

    def test_rejected_targets_carry_no_identity_or_numeric_loss(self):
        """An invisible target and an invalid preview must stay out of the ranking."""
        self.fx.visible.pop(0)
        self.choose()
        self.assertIsNone(self.view.Rows[0].Target)
        self.assertIn("alt_reason=visibility_or_safety", self.fields())
        self.fx.visible.append(attacks.ref(10))
        self.fx.preview[10] = (1, 1, 0, 0, 0)
        self.view = bind_review(self.fx, self.visible)
        self.choose()
        row = self.event()
        self.assertEqual(("none", "attack_gate"), (row["alt_status"], row["alt_reason"]))
        self.assertNotIn("alt_score", row)

    def test_superseded_action_and_epoch(self):
        """Reject a different actor, command, target, score or committed state at the same index."""
        unit, action, index, score = self.choose()
        for changed in ((self.fx.victim, action, index, score), (unit, action, 0, score),
                        (unit, action, index, score + 1)):
            self.assertEqual("", self.fields(changed))
        action.AbilityObjectRef.ObjectID = 121
        self.assertEqual("", self.fields())
        action.AbilityObjectRef.ObjectID = 120
        self.fx.index += 1
        self.assertEqual("", self.fields())
        self.fx.index -= 1
        self.fx.history.GetGameStateFromHistory.return_value = object()
        self.assertEqual("", self.fields())

    def test_native_list_changed(self):
        """Ordered secondaries and active primary slots must still match the value copy."""
        _, action, _, _ = self.choose()
        target = action.AvailableTargets[0]
        target.AdditionalTargets.append(attacks.ref(22))
        self.assertIn("alt_reason=changed_list", self.fields())
        changed = deepcopy(target)
        changed.AdditionalTargets[0].ObjectID = 23
        self.assertFalse(self.view.SameTargets(target, changed))
        target.AdditionalTargets.clear()
        target.PrimaryTarget.ObjectID = 7
        self.assertNotIn("alt_target=", self.fields())
        action.AvailableTargets.clear()
        self.assertEqual("", self.fields())

    def test_repeat_limit_falls_through_to_third(self):
        """An exhausted alternative cannot hide a weaker but usable third target."""
        third = deepcopy(self.fx.targets[0])
        third.PrimaryTarget.ObjectID = 12
        self.fx.targets.append(third)
        self.fx.objects[12] = deepcopy(self.fx.enemy)
        self.fx.objects[12].ObjectID = 12
        self.fx.objects[12].GetMyTemplateName = lambda: "Other|Type"
        self.fx.visible.append(attacks.ref(12))
        self.fx.preview[12] = (1, 1, 0, 30, 0)
        self.choose()
        self.assertIn("|alt_target=10|", self.fields())
        self.uses.append(NS(UnitID=1, AbilityID=120, TargetID=10, Count=1))
        row = self.event()
        self.assertEqual((12, "Other/Type"), (row["alt_target"], row["alt_type"]))
        self.uses.append(NS(UnitID=1, AbilityID=120, TargetID=12, Count=1))
        self.assertIn("alt_status=none|alt_reason=submission_gate", self.fields())

    def test_coverage_and_partial_scan(self):
        """Incomplete evidence cannot produce a spurious runner-up or claim no other target."""
        self.choose()
        self.view.Rows.pop()
        self.assertIn("alt_reason=incomplete_scan", self.fields())
        for _ in range(255):
            self.view.Reject(130, 0, "gate")
        self.view.NoteAttackScore(120, 1, self.fx.targets[1], 70, False, "gate")
        self.assertEqual(256, len(self.view.Rows))
        self.assertIn("alt_status=unknown|alt_reason=capture_limit", self.fields())

    def test_moving_attack_uses_corrected_score_once(self):
        """Use the actual melee path, a path penalty and two targets of one ability."""
        case = melee.ReadyExplosionAttackSelectionTests()
        case.setUp()
        case.sword.AvailableTargets.append(case.combat.targets[1])
        case.combat.env["Mission"].ExposureRisk = lambda _, tile, __: 10 if tile == case.landing else 0
        self.install(case.combat)
        _, action, index, _ = self.choose()
        self.assertEqual((121, 1), (action.AbilityObjectRef.ObjectID, index))
        row = self.event()
        self.assertEqual((True, True, 10), (row["target_requires_move"], row["alt_requires_move"], row["alt_target"]))
        self.assertAlmostEqual(6.5, row["target_score"] - row["alt_score"])
        self.assertEqual(4, case.cache.BuildPathToTile.call_count)
        self.assertEqual(2, case.read_explosions.call_count)

    def install_objective(self):
        """Install the real objective scorer and a native object in slot zero."""
        obj = NS(ObjectID=90, bRemoved=False, Health=8, IsTargetable=lambda _: True,
                 Class=NS(Name="XComGameState_Destructible"))
        f = self.fx
        f.targets[0].PrimaryTarget.ObjectID = 90
        f.objects[90] = obj
        f.attacker.TargetIsEnemy = lambda target: target == 90
        f.preview[90] = (1, 1, 0, 100, 0)
        f.preview[11] = (8, 8, 0, 100, 0)
        f.env.update(XComGameState_Unit=lambda state: None if state is obj else state,
                     XComGameState_Destructible=lambda state: obj if state is obj else None,
                     Helpers=NS(IsObjectiveTarget=lambda target: target == 90), Visibility=self.visible,
                     IsTransmitterRelay=lambda state: state is obj, HasUnfinishedTransmitterPlantObjective=lambda: True,
                     RelayHasNoRadialEvent=lambda target: True,
                     ScoreRelayOpportunity=attacks.load_uc_function(attacks.COMBAT, "ScoreRelayOpportunity"))
        body = function_body(f.source, "ScoreObjectiveAttack")
        body = body.replace("class'X2TacticalVisibilityHelpers'.static.", "Visibility.")
        body = body.replace("class'Helpers'.static.", "Helpers.")
        body = body.replace("HitChance = Clamp(Ability.GetShotBreakdown(Target, Breakdown), 0, 100);",
                            "HitChance, Breakdown = Ability.GetShotBreakdown(Target); HitChance = Clamp(HitChance,0,100);")
        body = body.replace("Ability.GetDamagePreview(Target.PrimaryTarget, MinDamage, MaxDamage, AllowsShield);",
                            "MinDamage, MaxDamage, AllowsShield = Ability.GetDamagePreview(Target.PrimaryTarget);")
        body = re.sub(r"return ([^;]+);", r"return (\1, AttackTile);", body)
        f.bind("ScoreObjectiveAttack", "SourceUnit,Ability,Target,VisibleEnemies,AttackTile", "MeleePenalty=0;"+body)
        self.view = bind_review(f, self.visible)

    def test_objective_is_a_distinct_visible_alternative(self):
        """Run actual objective eligibility and relay scoring, then hide the objective."""
        self.install_objective()
        self.choose()
        row = self.event()
        self.assertEqual((11, 90, "object", "TransmitterRelay", 5, False),
                         tuple(row[k] for k in ("target", "alt_target", "alt_kind", "alt_type",
                                                "alt_score", "alt_requires_move")))
        self.visible.CanXComSquadSeeTarget.return_value = False
        self.assertIn("alt_status=none|alt_reason=visibility_or_safety", self.fields())
        self.assertNotIn("TransmitterRelay", self.fields())

    def test_replacement_uses_only_its_own_ability(self):
        """A later winner owns its ranking even for the same unit and same primary."""
        unit, action, index, score = self.choose()
        second = deepcopy(action)
        second.AbilityObjectRef.ObjectID = 122
        self.fx.objects[122] = NS(OwnerStateObject=attacks.ref(1), GetMyTemplateName=lambda: "AnotherShot")
        self.view.NoteAttackScore(122, 0, second.AvailableTargets[0], 4, False, "attack_gate")
        self.view.NoteAttackScore(122, 1, second.AvailableTargets[1], score+10, False, "attack_gate")
        replacement = (unit, second, index, score+10)
        self.view.BindWinner(*replacement)
        self.assertEqual("", self.fields())
        self.order = replacement
        row = self.event()
        self.assertEqual((4, score+10), (row["alt_score"], row["target_score"]))
        self.view.BindWinner(unit, action, -1, score)
        self.assertEqual("", self.fields())

    def test_blast_exclusion_is_not_a_score(self):
        """A dangerous landing cannot appear as a scored alternative."""
        case = melee.ReadyExplosionAttackSelectionTests()
        case.setUp()
        case.sword.AvailableTargets.append(case.combat.targets[1])
        case.native.destructible(40, case.native.radial(case.landing, case.landing), ready=True)
        self.install(case.combat)
        self.choose()
        row = self.event()
        self.assertEqual((11, "none", "blast_zone"), (row["target"], row["alt_status"], row["alt_reason"]))
        self.assertNotIn("alt_score", row)

    def test_history_changes_during_visibility_check(self):
        """A new committed frame during inspection cancels even a complete comparison."""
        self.choose()
        def advance(_):
            """Model replacement of the history frame inside the native visibility call."""
            self.fx.index += 1
            return self.fx.visible
        self.view.ReadVisible = advance
        self.assertEqual("", self.fields())

    def test_native_multi_primary_comparison(self):
        """Use the production Faceoff branch with explicit native group scores and safe secondaries."""
        f = self.fx
        f.ability.GetMyTemplateName = lambda: "Faceoff"
        f.targets[0].AdditionalTargets.append(attacks.ref(11))
        f.targets[1].AdditionalTargets.append(attacks.ref(10))
        body = function_body(f.source, "ChooseAction")
        body = body[body.index("if (AbilityName == 'Faceoff')"):body.index("if (AbilityName == 'ChainShot'")]
        body = re.sub(r"for \(Index = 0; Index < Candidate.AvailableTargets.Length\s*&& Index < 16; \+\+Index\)",
                      "for Index in range(min(Candidate.AvailableTargets.Length,16))", body)
        body = body.replace("class'APX_NativeMultiTarget'.static.", "Multi.")
        scan = compile_fragment("Faceoff", "UnitState,Ability,Actions,VisibleEnemies,TargetReview,HunkerRecorder=None",
            'Score=-10000; AbilityName="Faceoff"; bRoutineReloadPolicy=false; foreach Actions(Candidate) {'
            +body+"} return (UnitState,Action,TargetIndex,Score);",
            dict(Multi=NS(ScoreFaceoff=lambda _, __, target, ___: target.PrimaryTarget.ObjectID * 3)))
        args = f.attacker, f.ability, f.actions, f.visible
        self.order = scan(*args, self.view)
        self.assertEqual(scan(*args, None), self.order)
        self.view.BindWinner(*self.order)
        row = self.event()
        self.assertEqual((11, 10, 33, 30), tuple(row[k] for k in ("target", "alt_target", "target_score", "alt_score")))

    def test_focus_changes_the_winner_before_recording(self):
        """A focus correction affects the stored comparison exactly once."""
        f = self.fx
        f.ability.GetMyTemplateName = lambda: "StandardShot"
        f.defaults.AttackAbilities.append("StandardShot")
        _, _, before, top = f.choose()
        self.assertEqual(1, before)
        focus = Mock(return_value=75.0)
        f.env["Focus"].LegalShotFocusBonus = focus
        self.choose(RangedFocusTargetID=10)
        row = self.event()
        self.assertEqual((10, 11, top), (row["target"], row["alt_target"], row["alt_score"]))
        self.assertGreater(row["target_score"], top)
        self.assertEqual(2, focus.call_count)

    def test_invalid_path_is_never_an_alternative(self):
        """Failure of the native path gate must not become a low-scoring legal option."""
        self.fx.env["HasRequiredMeleePath"] = lambda _, target, *_args: (target.ObjectID != 10, 0, 0, UCArray())
        self.choose()
        row = self.event()
        self.assertEqual(("none", "melee_gate"), (row["alt_status"], row["alt_reason"]))
        self.assertNotIn("alt_target", row)
