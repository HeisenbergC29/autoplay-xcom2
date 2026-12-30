"""#396, #470, #472, #476, #478, #480, #482, #484. Test shot choices and one-cycle damage estimates."""
from decision_flow import decision_flow
from contextlib import contextmanager
from itertools import product
from types import SimpleNamespace as NS
import os
from pathlib import Path
import re
import unittest
from unittest.mock import Mock, patch

import test_bind_release_attack as attacks
import hunker_fixture
from test_live_unit_stats import UCArray
from test_routine_contact_budget_v55 import compile_fragment
from test_ui_gating import function_body
from uc_math import load_uc_function


def install_reader(f):
    """Compile the real UC methods with fixtures for classes, history and the priority gate."""
    source = (attacks.CLASSES/"APX_RegenerationChoice.uc").read_text()
    review = NS(ObservedHistory=None, ObservedFrame=None, Rows=UCArray())
    priority = NS(PriorityReason=Mock(return_value="clear"))
    env = dict(f.env, EndProjection=Mock(return_value=False), Capture=review, Priority=priority, MakeRow=NS, MaxInt=2**31 - 1, eTeam_Alien="Alien",
               eHostility_Offensive="offensive", eGameRule_PlayerTurnBegin="begin",
               GetClassDefaultObject=Mock(return_value=None), RegenBinding=NS(DeclaredTick=None),
               X2AbilityCost_ActionPoints=lambda c: c,
               X2Effect_Regeneration=lambda e: e if getattr(e, "is_regen", False) else None)
    env["ExactDamageLimit"] = int(re.search(r"const ExactDamageLimit = (\d+);", source)[1])
    env["PostShieldDamage"] = load_uc_function(attacks.CLASSES/"APX_BindMiss.uc", "PostShieldDamage")
    env["BindingComparison"] = compile_fragment("BindingComparison", "bHasReference,bSameBinding",
                                                 function_body(attacks.COMBAT.read_text(), "BindingComparison"), env)
    for name, args in re.findall(r"\bfunction\s+(?:float |bool |int |string )?(\w+)\(([^)]*)\)\s*\{", source):
        params = ",".join(arg.split()[-1] for arg in args.split(","))
        body = function_body(source, name)
        body = body.replace("class'APX_RegenBinding'.default.", "RegenBinding.")
        if name == "ReadAimModifiers":
            params += "=False"
            body = body.replace("class'APX_RepositionPlanner'.static.", "")
            body = body.replace("class'X2AbilityToHitCalc_StandardAim'.default.", "AimDefaults.")
        if name in ("ReadAimSnapshot", "StandardChance"):
            body = body.replace("class'UIShellDifficulty'.default.", "UIDefaults.")
            body = body.replace("`TacticalDifficultySetting", "DifficultyIndex()")
        if name == "StandardChance":
            body = body.replace("local AimModifiers Mods;", "Mods = MakeRow();")
        if name == "CountAimSoldiers":
            params += "=False"
            body = body.replace("foreach History.IterateByClassType(class'XComGameState_Unit', UnitState)",
                                "foreach History.Units(UnitState)")
        if name == "CurrentReplyChances":
            body = "ActiveMods = MakeRow(); SpentMods = MakeRow();" + body
            body = re.sub(r"return ([^;]+);", r"return (\1, ChanceX, ChanceY);", body)
        if name == "ReadFollowUpChances":
            body = "Opening = MakeRow(); Reply = MakeRow();" + body
            body = re.sub(r"return ([^;]+);", r"return (\1, ChanceB, HitX, HitY, MissX, MissY);", body)
        body = re.sub(r"class'([\w]+)'(?!\.static)", r'"\1"', body)
        body = body.replace("class'APX_CombatPlanner'.static.", "")
        body = body.replace("class'XComEngine'.static.", "")
        body = body.replace("class'APX_LastSoldier'.static.", "Priority.")
        body = body.replace("class'APX_ShotOffers'.static.EndsAction", "EndProjection")
        body = re.sub(r"\b(Rows|ObservedHistory|ObservedFrame)\b", r"Capture.\1", body)
        if name == "HasSingleShotTable":
            body = body.replace("for (Index = 0; Index < eHit_MAX; ++Index)", "for Index in range(eHit_MAX)")
        if name == "ExportConeRolls":
            body = body.replace("local SingleShotTally Shares;", "Shares=MakeRow();")
            body = body.replace("Grazed *= GrazeMultiplier;", "Grazed=int(Grazed*GrazeMultiplier);")
        if name == "AddSingleShotRoll":
            # WOTC's int *= float writes an integer back to the local operand.
            body = body.replace("Damage *= GrazeMultiplier;", "Damage = int(Damage * GrazeMultiplier);")
        if name == "AddSingleShotDamage":
            body = body.replace("class'APX_BindMiss'.static.", "")
        if name == "EstimateProtectedShot":
            params = params.replace("DamageThreshold,ThresholdChance", "DamageThreshold=0,ThresholdChance=None")
            params = params.replace("HealBudget,ExpectedHealing","HealBudget=0,ExpectedHealing=None")
            body = "Requested = ThresholdChance != none; WithHeal = ExpectedHealing != none;" + body
            body = body.replace("local SingleShotTally Tally;",
                                "Tally = MakeRow(LethalWeight=0, ThresholdWeight=0, LossWeight=0.0, ShieldWeight=0.0, HealWeight=0.0);")
            body = re.sub(r"return ([^;]+);", r"return (\1, KillChance, ExpectedLoss, ExpectedShieldLoss,"
                          r" ThresholdChance, ExpectedHealing)[:4 + int(Requested) + int(WithHeal)];", body)
        if name == "EstimateSingleShot":
            body = "UnusedShieldLoss = 0;" + body.replace("UnusedShieldLoss);", "UnusedShieldLoss)[:3];")
        if name == "HeavyHitValue":
            body = "Part=MakeRow(**vars(Part)); Loss=0; Kills=0; Total=0;" + body
        if name == "BuildHitOutcomes":
            body = body.replace("for (Index = 0; Index <= Last; ++Index)", "for Index in range(Last + 1)")
            # UC adds a copy of the struct. Give each iteration its own Python object.
            body = body.replace("Roll.Weight = 0;", "Roll = MakeRow(); Roll.Weight = 0;")
        if name == "BuildOpeningOutcomes":
            body = "Miss = MakeRow();" + body.replace(
                "for (Index = 0; Index < Outcomes.Length; ++Index)", "for Index in range(Outcomes.Length)")
        if name == "EstimateConditionalFollowUp":
            body = "Choice = MakeRow(); Weighted = MakeRow();" + body
            body = re.sub(r"return ([^;]+);", r"return (\1, KillX, KillY, ExpectedLoss);", body)
        if name in ("EstimateSpreadPair", "ChooseAfterDamage"):
            body = "PairKill = 0; PairLoss = 0;" + body.replace(
                "bKnown = EstimateShotPair(", "bKnown, PairKill, PairLoss = EstimateShotPair(")
        if name in ("EstimateShotPair", "EstimateSpreadPair"):
            body = re.sub(r"return ([^;]+);", r"return (\1, KillChance, ExpectedLoss);", body)
        if name == "TickGate":
            body = re.sub(r"return ([^;]+);", r"return (\1, TickDetail);", body)
        if name == "ReadTick":
            params = params.replace("bTraceBinding,bBeforeTurn","bTraceBinding=False,bBeforeTurn=False")
            body = body.replace("Gate = TickGate(", "Gate, TickDetail = TickGate(")
            body = re.sub(r"return ([^;]+);", r"return (\1, Heal, TickDetail);", body)
        if name == "AdjustShot":
            params += "=None"
            body = 'Heal = 0; TickDetail = "";' + body.replace(
                "Gate = ReadTick(", "Gate, Heal, TickDetail = ReadTick(")
        if name == "Remember":
            body = "Row = MakeRow();" + body
        env[name] = compile_fragment(name, params, body, env)
    review.Remember = env["Remember"]
    review.Describe = env["Describe"]
    f.env["Regeneration"].AdjustShot = env["AdjustShot"]
    return review, NS(**env)


def install_defense(f, name, risk=12):
    """Compile real Aid and Hunker scores with an explicit contact risk and native availability."""
    f.defaults.SupportAbilities = UCArray(["AidProtocol"])
    f.defaults.HunkerAbilities = UCArray(["HunkerDown"])
    f.defaults.ReloadAbilities = UCArray()
    f.attacker.IsBurning = lambda: False
    f.attacker.IsUnitAffectedByEffectName = lambda *_: False
    f.attacker.stats["eStat_HP"] = 10
    f.enemy.IsMeleeOnly = lambda: True
    f.other.IsMeleeOnly = lambda: False
    mission = attacks.COMBAT.with_name("APX_MissionPlanner.uc")
    f.env["Mission"] = NS(TileDistance=lambda *_: 10, ThreatRiskAtTile=lambda *_: risk,
                         CombinedExposure=load_uc_function(mission, "CombinedExposure"))
    f.env["Capture"] = lambda *_: None
    f.env["ReadContacts"] = lambda unit, visible, contacts, reactions: contacts.append(attacks.ref(11))
    for fn in ("ScoreAidDefense", "ScoreHunkerDefense"):
        f.env[fn] = load_uc_function(attacks.COMBAT, fn)
    body = re.sub(r"return ([^;]+);", r"return (\1, RangedThreats, NearbyMelee);",
                  function_body(f.source, "DefensiveRisk"))
    f.env["NewGuard"] = lambda: hunker_fixture.guard(f)
    f.bind("DefensiveRisk", "UnitState,VisibleEnemies,RangedThreats,NearbyMelee,Guard=None",
           "TotalRisk = 0; WorstRisk = 0;" + body)
    f.bind("AidRecipientGate", "SourceUnit,TargetUnit")
    for fn, args in (("ScoreSupport", "SourceUnit,TargetUnit,AbilityName,VisibleEnemies,Exposure=None,AidReview=None,RecipientID=0"),
                     ("BestSupportTarget", "UnitState,Candidate,AbilityName,AidContacts,AidExposure,BestValue,AidReview=None"),
                     ("FindSelfTarget", "Action,UnitID"),
                     ("ScoreSelfAction", "UnitState,Ability,AbilityName,VisibleEnemies,bSquadOverwatchSafe,"
                                         "bRecentContact,bRoutineReloadPolicy,iConditionalPaidReload,ContactHistoryIndex=0,HunkerRecorder=None")):
        body = function_body(f.source, fn)
        if fn in ("ScoreSelfAction", "ScoreSupport"):
            body = "RangedThreats = 0; NearbyMelee = 0;" + body.replace(
                "Risk = DefensiveRisk(", "Risk, RangedThreats, NearbyMelee = DefensiveRisk(")
        if fn == "ScoreSelfAction":
            body = "Guard = none;" + body.replace("new class'APX_HunkerDefense'", "NewGuard()")
            body = re.sub(r"return ([^;]+);", r"return (\1, iConditionalPaidReload);", body)
        if fn == "BestSupportTarget":
            body = body.replace("return BestIndex;", "return (BestIndex, BestValue);")
        if fn == "FindSelfTarget":
            body = body.replace("for (Index = 0; Index < Action.AvailableTargets.Length; ++Index)",
                                "for Index in range(Action.AvailableTargets.Length)")
        f.bind(fn, args, body)
    f.objects[130] = NS(ObjectID=130, OwnerStateObject=attacks.ref(1), GetMyTemplateName=lambda: name,
                        GetMyTemplate=lambda: NS(AbilityMultiTargetStyle=None))
    if name == "HunkerDown":
        hunker_fixture.install(f)
    f.actions.append(NS(AbilityObjectRef=attacks.ref(130), AvailableCode="AA_Success",
                        bInputTriggered=True, bFreeAim=False, AvailableTargets=UCArray([
                            NS(PrimaryTarget=attacks.ref(1), AdditionalTargets=UCArray())])))


def decide(f, review, move_score=0, move_allowed=False):
    """Run actual MakeDecision combat, move acceptance and pre-dispatch marker fragments."""
    import test_target_alternative_v95 as evidence
    # MakeDecision constructs a new observation list on every pass.
    review.Rows.clear()
    driver = evidence.controller(f, UCArray())
    found, action, index, score = f.choose(include_defense=True, RegenReview=review, ContactHistoryIndex=f.index)
    assert found
    make = decision_flow(evidence.CONTROLLER)
    start = make.index('if (TraceCandidateAction(UnitState, "combat"')
    combat = make[start:make.index("if (MeleeContactEvidence", start)].rstrip().removesuffix("}")
    start = make.index("if (bCandidateMove\n            && TraceCandidateMove(UnitState, CandidatePath, Score)")
    move = make[start:make.index("if (MissionMoveOutcome", start)]
    start = make.index("if (RegenReview != none)")
    record = make[start:make.index("if (bMove)", start)]
    marker = Mock()
    env = dict(f.env, CanUseAction=driver.CanUseAction, CanUseMove=lambda *_: move_allowed,
               bPenalizedMissionMove=False,
               MissionRecorder=NS(Marker=marker), RegenReview=review, FocusHistoryIndex=f.index,
               TargetReview=None, TraceCandidateAction=lambda *_: True, TraceCandidateMove=lambda *_: True)
    body = ('BestScore = 2; BestLocations = UCArray(); BestUnit = none; bMove = false; bArea = false;'
            'CandidatePath = UCArray([1, 2]); iCandidateEmergencyRoute = 0; CandidateRouteGoal = 2;'
            'iCandidateRoutine = 0; iCandidateFirstBlue = 0; bContactSearch = false;'
            'MissionMovePlanner = "mission"; CandidateContactEvidence = ""; DeferredBudgetPrefix = UCArray();'
            'bCandidateMove = MoveScore > 0;' + combat + 'Score = MoveScore;' + move + record +
            'return (BestAction.AbilityObjectRef.ObjectID, bMove, BestScore);')
    run = compile_fragment("Rank", "UnitState,Candidate,TargetIndex,Score,MoveScore", body, env)
    result = run(f.attacker, action, index, score, move_score)
    return result, marker


def movement_score(f, current, endpoint, gain=24):
    """Run real movement gates, attack opportunity reader and final healthy reposition comparison."""
    mission = attacks.COMBAT.with_name("APX_MissionPlanner.uc")
    source = mission.read_text()
    useful = load_uc_function(mission, "IsUsefulReposition")
    if not useful(gain, current, endpoint, 1, 5):
        return 0
    f.tpl.AbilityToHitCalc.IsA = lambda _: False
    f.rules.GetGameRulesCache_Unit = lambda ref, out: setattr(out, "AvailableActions", f.actions) is None
    env = dict(f.env, New=NS, ActionPointsAfterBlueMove=lambda *_: True,
               X2AbilityCost_ActionPoints=lambda cost: cost, default=f.defaults)
    ap = function_body(source, "CanAttackWithActionPoints").replace(
        "foreach Ability.GetMyTemplate().AbilityCosts(Cost)", "for Cost in Ability.GetMyTemplate().AbilityCosts")
    for index, key in (("PointIndex", "Points"), ("TypeIndex", "APCost.AllowedTypes")):
        ap = ap.replace(f"for ({index} = 0; {index} < {key}.Length; ++{index})", f"for {index} in range({key}.Length)")
    env["CanAttackWithActionPoints"] = compile_fragment("AP", "Ability,UnitState,Points", ap, env)
    body = function_body(source, "GetMoveAttackOptions").replace("local GameRulesCache_Unit Cache;", "Cache = New();")
    body = body.replace("class'APX_CombatPlanner'.static.", "").replace("class'APX_CombatPlanner'.default.", "default.")
    body = body.replace("return;", "return (BestNow, BestAfterMove);") + "return (BestNow, BestAfterMove);"
    now, after = compile_fragment("MoveOpportunity", "UnitState,VisibleEnemies,Lines=None", body, dict(env,INDEX_NONE=-1))(f.attacker, f.visible)
    reposition = load_uc_function(mission, "ScoreCombatReposition")
    penalty = load_uc_function(mission, "MoveOpportunityPenalty")
    return reposition(gain, current, endpoint, 1, 1) - penalty(now, after, 1, current-endpoint)


def component(damage=0, spread=0, plus=0, pierce=0):
    """Supply the four known weapon fields for an ordinary hit."""
    return NS(Damage=damage, Spread=spread, PlusOne=plus, Pierce=pierce)


class RegenerationTests(unittest.TestCase):
    """Use the production scan and two candidate targets with current active effect references."""

    def setUp(self):
        """One standard point, an 85% shot for three HP and a competing two-HP shot."""
        f = self.f = attacks.BindReleaseTests()
        f.setUp()
        f.enemy.AppliedEffects.clear()
        f.attacker.ActionPoints = UCArray(["standard"])
        f.attacker.NumActionPoints = lambda *args: len(f.attacker.ActionPoints)
        f.attacker.IsConcealed = lambda: False
        f.tpl.Hostility = "offensive"
        f.hit.bIgnoreBaseDamage = False
        f.hit.DamageTag = ""
        f.ability.bRemoved = False
        f.ability.SourceWeapon = attacks.ref(180)
        self.item = NS(ObjectID=180, OwnerStateObject=attacks.ref(1), bRemoved=False)
        f.ability.GetSourceWeapon = lambda: self.item
        self.cost = NS(Class="X2AbilityCost_ActionPoints", bFreeCost=False, bMoveCost=False,
                       GetPointCost=lambda *args: 1, AllowedTypes=UCArray(["standard"]))
        f.tpl.AbilityCosts = UCArray([self.cost])
        f.enemy.GetArmorMitigationForUnitFlag.return_value = 0
        f.other.GetArmorMitigationForUnitFlag.return_value = 0
        f.preview.update({10: (3, 3, 0, 85, 0), 11: (2, 2, 0, 85, 0)})
        tick = Mock(side_effect=AssertionError("no effect execution"))
        self.effect = attacks.effect_template("X2Effect_Regeneration", "RenamedHeal", HealAmount=2,
            MaxHealAmount=0, HealthRegeneratedName="", EventToTriggerOnHeal="", EffectTickedFn=tick,
            RegenerationTicked=tick, WatchRule="begin", bInfiniteDuration=True,
            bTickWhenApplied=False, bIgnorePlayerCheckOnTick=False, bCanTickEveryAction=False,
            ApplyOnTick=UCArray(), TickTriggers=UCArray(), is_regen=True, bRemoveWhenSourceDamaged=False)
        self.state = f.objects[222] = attacks.effect_state(222, self.effect, source=10, target=10)
        self.state.ApplyEffectParameters.PlayerStateObjectRef = attacks.ref(9)
        self.state.iTurnsRemaining = 1
        self.review, self.reader = install_reader(f)

    def test_native_ranking_changes_only_with_the_active_effect(self):
        """Switch targets on a current heal, then restore the original order when the link vanishes."""
        f = self.f
        before = f.choose()
        self.assertEqual(0, before[2])
        f.enemy.AffectedByEffects.append(attacks.ref(222))
        healed = f.choose()
        self.assertEqual(1, healed[2])
        self.assertAlmostEqual(5 + (2*8+4)*0.85, healed[3])
        f.enemy.AffectedByEffects.clear()
        self.assertEqual(before, f.choose())
        self.effect.EffectTickedFn.assert_not_called()

    def test_controller_uses_existing_defense_when_it_wins(self):
        """Aid and Hunker can win, but neither gets a fixed bonus for facing regeneration."""
        f = self.f
        f.targets.pop()
        for name, risk in (("AidProtocol", 12), ("HunkerDown", 23)):
            with self.subTest(name=name):
                f.actions[:] = [a for a in f.actions if a.AbilityObjectRef.ObjectID == 120]
                f.enemy.AffectedByEffects.clear()
                install_defense(f, name, risk)
                before, log = decide(f, self.review)
                self.assertEqual((120, False), before[:2])
                log.assert_not_called()
                f.enemy.AffectedByEffects.append(attacks.ref(222))
                for _ in range(2):
                    choice, marker = decide(f, self.review)
                    self.assertEqual((130, False), choice[:2])
                    self.assertTrue(15.2 < choice[2] < 28.8)
                    marker.assert_called_once()
                    kind, detail = marker.call_args.args
                    self.assertEqual("regeneration_choice", kind)
                    self.assertIn("gate=turn_begin", detail)
                    self.assertIn("expected_recovered_hp=1.7", detail)
                    self.assertIn("selected=other_action winner_ability=130 winner_target=1", detail)
                    f.actions.reverse()

    def test_controller_retreat_needs_real_relief_and_valid_endpoint(self):
        """The adjusted preview feeds both the shot and the existing move-opportunity cost."""
        f = self.f
        f.targets.pop()
        f.preview[10] = (2, 2, 0, 85, 0)
        install_defense(f, "HunkerDown", 0)
        self.assertEqual(120, decide(f, self.review, movement_score(f, 45, 28), True)[0][0])
        f.enemy.AffectedByEffects.append(attacks.ref(222))
        for endpoint, allowed, expected in ((28, True, True), (28, False, False), (40, True, False)):
            with self.subTest(endpoint=endpoint, allowed=allowed):
                score = movement_score(f, 45, endpoint)
                if endpoint == 28:
                    self.assertAlmostEqual(26 - 8.4, score)
                choice, log = decide(f, self.review, score, allowed)
                self.assertEqual(expected, choice[1])
                self.assertIn("selected=move" if expected else "selected=shot", log.call_args.args[1])
        self.assertEqual(["standard"], f.attacker.ActionPoints)

    def test_unavailable_defense_and_lethal_hits_never_displace_a_better_shot(self):
        """Keep a legal last action even when all of its HP damage would be healed."""
        f = self.f
        f.targets.pop()
        install_defense(f, "AidProtocol")
        f.enemy.AffectedByEffects.append(attacks.ref(222))
        f.actions[1].AvailableCode = "AA_Cooldown"
        f.preview[10] = (2, 2, 0, 85, 0)
        choice, marker = decide(f, self.review)
        self.assertEqual((120, False), choice[:2])
        self.assertAlmostEqual(8.4, choice[2])
        self.assertIn("selected=shot", marker.call_args.args[1])
        f.actions[1].AvailableCode = "AA_Success"
        f.preview[10] = (10, 10, 0, 85, 0)
        choice, marker = decide(f, self.review)
        self.assertEqual((120, False), choice[:2])
        self.assertIn("expected_recovered_hp=0.0", marker.call_args.args[1])
        self.assertGreater(choice[2], 100)

    def test_marginal_heal_only_and_no_lethal_discount(self):
        """Check health ceilings, prior wounds, shields and mixed lethal endpoints independently."""
        extra = self.reader.ExtraHealing
        for hp, shield, damage, heal, expected in (
                (10, 0, 3, 2, 2), (9, 0, 3, 2, 1), (8, 0, 3, 2, 0),
                (10, 3, 3, 2, 0), (10, 2, 3, 2, 1), (10, 0, 10, 2, 0),
                (10, 0, 3, 20, 3), (3, 1, 5, 9, 0), (11, 0, 3, 2, 0)):
            self.assertEqual(expected, extra(hp, 10, shield, damage, heal))
        self.assertAlmostEqual(0.7, self.reader.ExpectedRecovery(10, 10, 0, 8, 11, 2, 70))
        for chance in (-1, 0, 101):
            self.assertEqual(0, self.reader.ExpectedRecovery(10, 10, 0, 3, 3, 2, chance))

    def test_finisher_prevents_existing_tick_on_kill_branch_only(self):
        """One verified half-chance finish prevents one expected point of healing."""
        f = self.f
        f.enemy.AffectedByEffects.append(attacks.ref(222))
        f.enemy.stats["eStat_HP"] = 3
        f.enemy.GetMaxStat.return_value = 8
        verified = NS(StandardRecovery=0,StandardKill=.5)
        args = (f.attacker,f.ability,f.enemy,40,3,3,3,50,50,None,verified)
        self.assertEqual(44,self.reader.AdjustShot(*args))
        verified.StandardKill = 0
        self.assertEqual(40,self.reader.AdjustShot(*args))
        verified.StandardKill = 1
        self.effect.WatchRule = "end"
        self.assertEqual(40,self.reader.AdjustShot(*args))

    def test_shot_pair_before_one_tick(self):
        """Exercise the UC estimator in both orders, including separate and shared targets."""
        estimate = self.reader.EstimateShotPair
        full = (10, 10, 0, 2)
        for target, first, second, kill, loss in (
                (full, (5, 80), (3, 60), 0, 3.96),
                ((8, 8, 0, 2), (5, 80), (3, 60), .48, 4.92),
                ((4, 4, 0, 2), (5, 80), (3, 60), .80, 3.32),
                ((4, 4, 0, 2), (5, 80), (6, 60), .92, 3.68),
                ((9, 10, 2, 2), (2, 100), (3, 100), 0, 4),
                ((4, 4, 2, 2), (3, 100), (3, 100), 1, 6),
                ((10, 10, 5, 2), (2, 100), (3, 100), 0, 5),
                ((10, 10, 0, 0), (5, 80), (3, 60), 0, 5.8),
                (full, (10, 0), (2, 100), 0, 0)):
            for a, b in ((first, second), (second, first)):
                with self.subTest(target=target, first=a, second=b):
                    known, chance, expected = estimate(*target, *a, *b, -1, -1)
                    self.assertTrue(known)
                    self.assertAlmostEqual(kill, chance)
                    self.assertAlmostEqual(loss, expected)
        separate = [estimate(*full, *shot, 0, 0, -1, -1) for shot in ((5, 80), (3, 60))]
        self.assertTrue(all(known and chance == 0 for known, chance, _ in separate))
        self.assertAlmostEqual(3, sum(loss for _, _, loss in separate))

    def test_shot_pair_requires_known_inputs(self):
        """Reject unknown or invalid inputs, clearing both outputs even for a certain kill."""
        estimate = self.reader.EstimateShotPair
        self.assertEqual((True, 0, 0), estimate(10, 10, 0, 0, 0, 100, 0, 0, 1, 99))
        for index, value in ((0, 0), (1, 9), (2, -1), (3, -1), (4, -1), (5, -1),
                             (5, 101), (6, -1), (7, -1), (7, 101)):
            args = [10, 10, 0, 2, 10, 100, 3, 60]
            args[index] = value
            with self.subTest(args=args):
                self.assertEqual((False, 0, 0), estimate(*args, 1, 99))

    def test_hit_weights_before_and_after_armor(self):
        """Check bonus endpoints, overlap and merged damage using the real armor preview."""
        rolls = UCArray(["stale"])
        for plus, armor, expected in (
                (0, 0, [(2, 100), (3, 100), (4, 100)]),
                (100, 0, [(3, 100), (4, 100), (5, 100)]),
                (25, 0, [(2, 75), (3, 100), (4, 100), (5, 25)]),
                (25, 2, [(1, 175), (2, 100), (3, 25)])):
            self.reader.BuildHitOutcomes(component(3, 1, plus), armor, rolls)
            self.assertEqual(expected, [(r.Damage, r.Weight) for r in rolls])

    def test_spread_pair_before_one_tick(self):
        """Run both orders through the UC entry point, including one shot and 8 x 8 rolls."""
        full = (10, 10, 0, 2, 0)
        armored = (2, 2, 0, 0, 2)
        absent = (component(), 0)
        estimate = self.reader.EstimateSpreadPair
        for target, first, second, kill, loss in (
                (full, (component(4, 1), 80), (component(5, 1), 60), .16, 347/75),
                (full, (component(4, 1, 25), 80), (component(5), 60), .20, 4.92),
                (armored, (component(3, 1), 100), absent, 1/3, 4/3),
                (armored, (component(3, 1, 0, 1), 100), absent, 2/3, 5/3),
                ((6, 6, 2, 1, 0), (component(4, 3, 50), 75), (component(5, 3, 50), 80), 207/392, 237/40)):
            for a, b in ((first, second), (second, first)):
                with self.subTest(target=target, first=a, second=b):
                    known, chance, expected = estimate(*target, *a, *b, -1, -1)
                    self.assertTrue(known)
                    self.assertAlmostEqual(kill, chance)
                    self.assertAlmostEqual(loss, expected)
        wounded = (9, 10, 2, 2)
        self.assertEqual(self.reader.EstimateShotPair(*wounded, 4, 75, 3, 50, -1, -1),
                         estimate(*wounded, 2, component(6), 75, component(4, pierce=1), 50, -1, -1))

    def test_spread_pair_rejects_bad_data_and_excess_work(self):
        """Reject either malformed shot before enumeration, even if armor would merge rolls."""
        estimate = self.reader.EstimateSpreadPair
        good = (component(5, 3, 50), 80)
        with patch.dict(estimate.__globals__, BuildHitOutcomes=Mock()) as env:
            for bad in ((component(-1), 100), (component(1, 2), 80), (component(4, -1), 80),
                        (component(5, 4), 80), (component(3, 1, -1), 80), (component(3, 1, 101), 80),
                        (component(4, pierce=-1), 80), (component(2**31 - 1, 0, 1), 80),
                        (component(4), -1), (component(4), 101)):
                for a, b in ((bad, good), (good, bad)):
                    self.assertEqual((False, 0, 0), estimate(10, 10, 0, 2, 20, *a, *b, 1, 99))
            env["BuildHitOutcomes"].assert_not_called()
        for heal, armor in ((-1, 0), (0, -1)):
            self.assertEqual((False, 0, 0), estimate(10, 10, 0, heal, armor, *good, *good, 1, 99))

    def test_unverified_or_custom_tick_does_not_change_the_winner(self):
        """Unknown mechanics, timing, tracking or ownership cannot be priced as a stock heal."""
        f = self.f
        reference = f.choose()
        f.enemy.AffectedByEffects.append(attacks.ref(222))
        params = self.state.ApplyEffectParameters
        for obj, key, wrong, gate in (
                (params.PlayerStateObjectRef, "ObjectID", 1, "owner_unknown"),
                (params.SourceStateObjectRef, "ObjectID", 11, "owner_unknown"),
                (params.TargetStateObjectRef, "ObjectID", 11, "owner_unknown"),
                (self.effect, "Class", "RenamedSubclass", "custom_effect"),
                (self.effect, "WatchRule", "end", "timing_unknown"),
                (self.effect, "bRemoveWhenSourceDamaged", True, "timing_unknown"),
                (self.effect, "EffectTickedFn", Mock(), "custom_tick"),
                (self.effect, "ApplyOnTick", UCArray([1]), "custom_tick"),
                (self.effect, "EventToTriggerOnHeal", "Chain", "custom_tick"),
                (self.effect, "HealAmount", 0, "custom_tick")):
            with self.subTest(field=key), patch.object(obj, key, wrong):
                result, detail = self.reader.TickGate(f.enemy, self.state, self.effect, "stale", False)
                self.assertEqual(gate, result)
                self.assertEqual(gate == "custom_tick", bool(detail))
                self.assertEqual(reference, f.choose())
        self.effect.HealthRegeneratedName = "Counter"
        self.effect.MaxHealAmount = 6
        f.targets.pop()
        install_defense(f, "AidProtocol")
        choice, marker = decide(f, self.review)
        self.assertEqual(120, choice[0])
        self.assertIn("gate=tracked_limit", marker.call_args.args[1])
        self.assertNotIn("expected_recovered_hp", marker.call_args.args[1])

    def test_tick_rejection_distinguishes_all_five_checks(self):
        """One fixture covers the stock case and simultaneous vetoes without executing a tick."""
        effect = self.effect
        other = Mock(side_effect=AssertionError("foreign callback ran"))
        bindings = (("match", effect.RegenerationTicked), ("missing", None), ("mismatch", other))
        for (binding, fn), apply, triggers, event, amount in product(
                bindings, (0, 2), (0, 1), (0, 1), (0, 4)):
            with self.subTest(binding=binding, apply=apply, triggers=triggers, event=event, amount=amount):
                effect.EffectTickedFn = fn
                effect.ApplyOnTick = UCArray([1] * apply)
                effect.TickTriggers = UCArray([1] * triggers)
                effect.EventToTriggerOnHeal = "Chained" if event else ""
                effect.HealAmount = amount
                stock = binding == "match" and (apply, triggers, event, amount) == (0, 0, 0, 4)
                expected = "" if stock else (
                    f"tick_fn={binding} tick_apply={apply} tick_triggers={triggers} "
                    f"tick_event={event} tick_heal={amount}")
                self.assertEqual(expected, self.reader.TickRejection(effect, False))
                gate, detail = self.reader.TickGate(self.f.enemy, self.state, effect, "stale", False)
                self.assertEqual(("turn_begin" if stock else "custom_tick", expected), (gate, detail))
        other.assert_not_called()
        effect.RegenerationTicked.assert_not_called()

    def test_tick_marker_keeps_all_causes_and_the_same_unrecorded_choice(self):
        """A missing callback and several simultaneous vetoes survive controller selection."""
        f = self.f
        f.targets.pop()
        f.enemy.AffectedByEffects.append(attacks.ref(222))
        install_defense(f, "AidProtocol")
        for callback, label in ((None, "missing"), (Mock(), "mismatch")):
            with self.subTest(binding=label):
                self.effect.EffectTickedFn = callback
                self.effect.ApplyOnTick = UCArray([1, 2])
                self.effect.TickTriggers = UCArray([1])
                self.effect.EventToTriggerOnHeal = "OtherEvent"
                self.effect.HealAmount = -1
                _, action, _, score = f.choose(include_defense=True)
                choice, marker = decide(f, self.review)
                self.assertEqual((action.AbilityObjectRef.ObjectID, False, score), choice)
                marker.assert_called_once()
                kind, detail = marker.call_args.args
                self.assertEqual("regeneration_choice", kind)
                fields = dict(part.split("=") for part in detail.split())
                self.assertEqual(("custom_tick", "shot"), (fields["gate"], fields["selected"]))
                self.assertEqual(fields["base"], fields["adjusted"])
                self.assertNotIn("expected_recovered_hp", fields)
                self.assertEqual((label, "2", "1", "1", "-1"), tuple(fields[key] for key in
                    ("tick_fn", "tick_apply", "tick_triggers", "tick_event", "tick_heal")))
                if callback is not None:
                    callback.assert_not_called()
        self.effect.RegenerationTicked.assert_not_called()

    def test_effect_identity_bounded_scan_and_multiple_sources(self):
        """No duplicate healing, including when a valid entry precedes an unresolved entry."""
        f = self.f
        read = self.reader.ReadTick
        self.assertEqual(("", 0, ""), read(f.history, f.enemy, 0, "stale"))
        f.objects[223] = attacks.effect_state(223, self.effect, source=10, target=10)
        for ids, expected in (([222], "turn_begin"), ([222, 222], "invalid_link"),
                              ([222, 404], "invalid_link"), ([222, 223], "multiple_effects"),
                              ([222]*65, "effect_limit")):
            f.enemy.AffectedByEffects[:] = [attacks.ref(i) for i in ids]
            gate, _, detail = read(f.history, f.enemy, 0, "stale")
            self.assertEqual((expected, ""), (gate, detail))
        f.enemy.AffectedByEffects[:] = [attacks.ref(222)]
        with patch.object(self.state, "bRemoved", True):
            self.assertEqual(("invalid_link", 0, ""), read(f.history, f.enemy, 0, "stale"))
        self.effect.bInfiniteDuration = False
        self.state.iTurnsRemaining = 0
        self.assertEqual(("timing_unknown", 0, ""), read(f.history, f.enemy, 0, "stale"))

    def test_action_and_priority_gates_do_not_change_unrelated_decisions(self):
        """No adjustment to free, unproven final costs, unsupported, urgent or unrelated previews."""
        f = self.f
        f.enemy.AffectedByEffects.append(attacks.ref(222))
        qualifies = self.reader.EndsOrdinaryTurn
        self.assertTrue(qualifies(f.attacker, f.ability))
        for obj, key, wrong in ((f.attacker, "ActionPoints", UCArray(["standard"]*2)),
                                (self.cost, "bFreeCost", True), (self.cost, "bMoveCost", True),
                                (self.cost, "AllowedTypes", UCArray(["other"])),
                                (self.item.OwnerStateObject, "ObjectID", 2),
                                (self.item, "bRemoved", True), (f.tpl.AbilityToHitCalc, "bReactionFire", True)):
            with self.subTest(field=key), patch.object(obj, key, wrong):
                self.assertFalse(qualifies(f.attacker, f.ability))
                self.assertEqual(0, f.choose()[2])
        self.reader.Priority.PriorityReason.return_value = "deadline"
        self.assertEqual(0, f.choose()[2])
        self.reader.Priority.PriorityReason.return_value = "clear"
        self.assertEqual(0, f.choose(CivilianMargin=0)[2])
        self.assertEqual(1, f.choose()[2])

    def test_snapshot_replacement_and_stale_record(self):
        """A same-index rewind cannot confirm a heal or leak a previous decision's evidence."""
        f = self.f
        f.enemy.AffectedByEffects.append(attacks.ref(222))
        before = f.frame

        def replaced():
            """Swap history frames while the current effect is being read."""
            f.frame = object()
            return self.effect

        with patch.object(self.state, "GetX2Effect", replaced):
            self.assertEqual(0, f.choose(RegenReview=self.review)[2])
        self.assertEqual([], self.review.Rows)
        f.frame = before
        _, action, index, score = f.choose(RegenReview=self.review)
        self.assertEqual("", self.review.Describe(42, f.victim, action, index, False, False, score))
        f.frame = object()
        self.assertEqual("", self.review.Describe(42, f.attacker, action, index, False, False, score))

    def test_miss_graze_and_kill_chance_are_preserved(self):
        """Discount only the ordinary success component, including with a possible kill."""
        f = self.f
        for low, high, chance, graze, expected in ((3, 3, 70, 10, 9.6), (8, 10, 80, 0, 6.4),
                                                   (10, 11, 90, 0, 0), (3, 3, 0, 0, 0)):
            f.preview[10] = (low, high, 0, chance, graze)
            f.enemy.AffectedByEffects.clear()
            score = f.env["ScoreAttackWithEvidence"]
            original, kill, miss = score(f.ability, f.targets[0], f.enemy)
            f.enemy.AffectedByEffects.append(attacks.ref(222))
            adjusted, after, new_miss = score(f.ability, f.targets[0], f.enemy)
            self.assertAlmostEqual(expected, original - adjusted)
            self.assertEqual((kill, miss), (after, new_miss))

    def test_existing_wounds_and_optional_recording(self):
        """A prior wound consumes the tick even without a hit. Logging never changes the ranking."""
        f = self.f
        f.targets.pop()
        install_defense(f, "AidProtocol")
        f.enemy.AffectedByEffects.append(attacks.ref(222))
        for hp, recovered, winner in ((10, 1.7, 130), (9, 0.85, 130), (8, 0.0, 120)):
            with self.subTest(hp=hp):
                f.enemy.stats["eStat_HP"] = hp
                _, action, _, score = f.choose(include_defense=True)
                actual, marker = decide(f, self.review)
                self.assertEqual((winner, False), actual[:2])
                self.assertEqual((action.AbilityObjectRef.ObjectID, False, score), actual)
                details = dict(pair.split("=") for pair in marker.call_args.args[1].split())
                self.assertFalse(any(key.startswith("tick_") for key in details))
                self.assertAlmostEqual(recovered, float(details["expected_recovered_hp"]))
                self.assertAlmostEqual(float(details["base"]) - 8*recovered, float(details["adjusted"]))
                if hp == 9:
                    self.assertAlmostEqual(0.04, actual[2] - float(details["adjusted"]))


# Static WOTC result slots. NativeContracts checks the order against the private SDK.
HIT_RESULTS = ("Success", "Crit", "Graze", "Miss", "LightningReflexes", "Untouchable",
               "CounterAttack", "Parry", "Deflect", "Reflect")


def shot_table(chance):
    """Provide a visible single-shot preview with only ordinary hits and misses."""
    slots = [0] * len(HIT_RESULTS)
    slots[HIT_RESULTS.index("Success")] = chance
    slots[HIT_RESULTS.index("Miss")] = 100 - chance
    return NS(ResultTable=slots, FinalHitChance=chance, HideShotBreakdown=False,
              bIsMultiShot=False, MultiShotHitChance=0, SpecialGuaranteedHit="", SpecialCritLabel="")


def aim_unit(oid, player=9, team="XCom", alive=True, removed=False, cosmetic=False):
    """Represent only SDK fields used by the living count and ownership checks."""
    template = NS(bIsCosmetic=cosmetic)
    return NS(ObjectID=oid, GetAssociatedPlayerID=lambda: player, GetTeam=lambda: team,
              IsAlive=lambda: alive, bRemoved=False, bRemovedFromPlay=removed, GetMyTemplate=lambda: template)


def aim_shot(oid, owner):
    """Make an independent StandardAim instance with example difficulty settings."""
    aim = NS(Class="X2AbilityToHitCalc_StandardAim", bMeleeAttack=False, bIndirectFire=False,
             bReactionFire=False, bGuaranteedHit=False, bHitsAreCrits=False, bMultiTargetOnly=False,
             FinalMultiplier=1.0, NormalSquadSize=4, ReasonableShotMinimumToEnableAimAssist=50,
             MaxAimAssistScore=95, BaseXComHitChanceModifier=UCArray([1.2, 1.1, 1, 1]),
             MissStreakChanceAdjustment=UCArray([10, 10, 15, 0]),
             SoldiersLostXComHitChanceAdjustment=UCArray([15, 10, 0, 0]))
    template = NS(AbilityToHitCalc=aim, Hostility="offensive", AbilityTargetStyle=object(),
                  AbilityMultiTargetStyle=None, AbilityMultiTargetEffects=UCArray(), TargetingMethod=None)
    return NS(ObjectID=oid, OwnerStateObject=attacks.ref(owner), bRemoved=False,
              GetMyTemplateName=lambda: "StandardShot", GetMyTemplate=lambda: template)


@contextmanager
def aim_scene(reader):
    """Bind one local player and frame. Stub native scaling with a selectable tactical index."""
    player = NS(ObjectID=9, GetTeam=lambda: "XCom", bRemoved=False, MissStreak=0)
    first, second = aim_shot(11, 1), aim_shot(12, 2)
    objects = {row.ObjectID: row for row in (player, first, second)}
    # UC compares frame references even when two snapshots have the same index.
    scene = NS(first=first, second=second, player=player, level=2, frame=Mock(HistoryIndex=7), objects=objects)
    scene.history = NS(GetGameStateForObjectID=objects.get, Units=[aim_unit(1), aim_unit(2)],
                       GetCurrentHistoryIndex=lambda: 7, GetGameStateFromHistory=lambda i: scene.frame if i == 7 else None)
    scene.rules = NS(GetLocalClientPlayerObjectID=lambda: 9)
    def scale(values):
        """Substitute the selected entry for the SDK's native tactical scaler."""
        return values[scene.level]

    with patch.dict(reader.ReadAimSnapshot.__globals__, XCOMHISTORY=scene.history, TACTICALRULES=scene.rules,
                    DifficultyIndex=lambda: scene.level, UIDefaults=NS(TacticalIndexThresholds=UCArray(range(5)))), \
            patch.dict(reader.StandardChance.__globals__, DifficultyIndex=lambda: scene.level,
                       UIDefaults=NS(TacticalIndexThresholds=UCArray(range(5)))), \
            patch.dict(reader.ReadAimModifiers.__globals__, ScaleTacticalArrayFloat=scale, ScaleTacticalArrayInt=scale,
                       AimDefaults=NS(ReasonableShotMinimumToEnableAimAssist=50)):
        yield scene


def read_chances(reader, scene, b=80, x=80, y=85, confirmed=True):
    """Use three visible ordinary previews and stale outputs to exercise the 9F entry point."""
    return reader.ReadFollowUpChances(scene.frame, scene.first, scene.second, confirmed,
                                      shot_table(b), b, shot_table(x), x, shot_table(y), y, -1, -1, -1, -1, -1)


class FollowUpTests(unittest.TestCase):
    """Share compiled UC estimators and bind a local player only for the aim tests."""

    @classmethod
    def setUpClass(cls):
        """Bind the native math, hit slots and actual armor calculation once."""
        env = dict(Regeneration=NS(), FMin=min, FMax=max, FClamp=attacks.BindReleaseTests.clamp,
                   Min=min, Max=max, eTeam_XCom="XCom", XComGameState_Player=lambda p: p,
                   X2AbilityToHitCalc_StandardAim=lambda aim: aim, X2AbilityTarget_Single=lambda style: style,
                   PreviewDamageAfterArmor=load_uc_function(attacks.COMBAT, "PreviewDamageAfterArmor"))
        source = attacks.COMBAT.with_name("APX_RepositionPlanner.uc").read_text()
        supports = function_body(source, "SupportsForecast").replace(
            "class'X2AbilityToHitCalc_StandardAim'", '"X2AbilityToHitCalc_StandardAim"')
        env["SupportsForecast"] = compile_fragment("SupportsForecast", "Ability,bStationary=False", supports, env)
        env.update({"eHit_" + name: index for index, name in enumerate(HIT_RESULTS)})
        env["eHit_MAX"] = len(HIT_RESULTS)
        _, cls.reader = install_reader(NS(env=env))

    def test_count_aim_soldiers(self):
        """Count every living noncosmetic XCOM unit but require two shooters owned by the player."""
        count = self.reader.CountAimSoldiers
        history = NS(Units=[aim_unit(1), aim_unit(2), aim_unit(3, player=8), aim_unit(4, team="Alien"),
                            aim_unit(5, alive=False), aim_unit(6, removed=True), aim_unit(7, cosmetic=True)])
        self.assertEqual(3, count(history, 9, 1, 2))
        for invalid in (0, 1, 3, 4, 5, 6, 7, 8):
            self.assertEqual(-1, count(history, 9, 1, invalid))
        history.Units[2].GetMyTemplate = lambda: None
        self.assertEqual(-1, count(history, 9, 1, 2))

    def test_aim_modifiers(self):
        """Check each tactical slot and reject an incomplete array before calling its scaler."""
        with aim_scene(self.reader) as scene:
            mods = NS()
            for level, expected in enumerate(((1.2, 10, 30), (1.1, 10, 20), (1, 15, 0), (1, 0, 0))):
                scene.level = level
                self.assertTrue(self.reader.ReadAimModifiers(scene.first, 2, 4, mods))
                self.assertEqual(expected, (mods.BaseFactor, mods.PerMiss, mods.SquadBonus))
            aim = scene.first.GetMyTemplate().AbilityToHitCalc
            for field in ("BaseXComHitChanceModifier", "MissStreakChanceAdjustment",
                          "SoldiersLostXComHitChanceAdjustment"):
                with patch.object(aim, field, UCArray([1, 1, 1])):
                    self.assertFalse(self.reader.ReadAimModifiers(scene.first, 2, 4, mods))

    def test_assisted_chance(self):
        """Truncate the scaled base before bonuses, retain high hits, and never wrap a large streak."""
        chance = self.reader.AssistedChance
        mods = NS(BaseFactor=1.1, Minimum=50, PerMiss=10, SquadBonus=10, Cap=95)
        self.assertEqual(53, chance(49, 3, mods))
        self.assertEqual(76, chance(51, 1, mods))
        self.assertEqual(95, chance(80, 1, mods))
        for base in range(96, 101):
            self.assertEqual(base, chance(base, 1, mods))
        self.assertEqual(-1, chance(50, 2**30, mods))

    def test_aim_snapshot(self):
        """Read both calculators in one frame and reject changes to the frame, player or difficulty."""
        with aim_scene(self.reader) as scene:
            opening, reply = NS(), NS()
            scene.player.MissStreak = 2
            scene.second.GetMyTemplate().AbilityToHitCalc.MissStreakChanceAdjustment[2] = 9
            args = scene.frame, scene.first, scene.second, opening, reply
            read = self.reader.ReadAimSnapshot
            self.assertEqual(2, read(*args))
            self.assertEqual((15, 9), (opening.PerMiss, reply.PerMiss))
            self.assertEqual(-1, read(Mock(HistoryIndex=7), *args[1:]))
            for obj, key, values in ((scene.history, "GetCurrentHistoryIndex", [7, 8]),
                                     (scene.history, "GetGameStateFromHistory", [scene.frame, None]),
                                     (scene.rules, "GetLocalClientPlayerObjectID", [9, 10])):
                with patch.object(obj, key, side_effect=values):
                    self.assertEqual(-1, read(*args))
            with patch.dict(read.__globals__, DifficultyIndex=Mock(side_effect=[2, 3])):
                self.assertEqual(-1, read(*args))

    def test_follow_up_streak(self):
        """Use the unadjusted threshold for B and each A shot. Never advance the actual player."""
        with aim_scene(self.reader) as scene:
            scene.player.MissStreak = 1
            for level, b, x, y, expected in (
                    (2, 49, 50, 49, (49, 50, 49, 65, 49)),
                    (2, 50, 50, 49, (65, 50, 49, 80, 49)),
                    (2, 0, 0, 100, (0, 0, 100, 0, 100)),
                    (0, 49, 50, 49, (58, 90, 58, 95, 58)),
                    (3, 100, 80, 85, (100, 80, 85, 80, 85))):
                with self.subTest(level=level, b=b):
                    scene.level = level
                    self.assertEqual((True, *expected), read_chances(self.reader, scene, b, x, y))
                    self.assertEqual(1, scene.player.MissStreak)

    def test_follow_up_chances_reject_unknowns(self):
        """Clear all five outputs for any unproven preview, unsupported shot or stale input."""
        cleared = (False, 0, 0, 0, 0, 0)
        with aim_scene(self.reader) as scene:
            for kwargs in (dict(confirmed=False), dict(b=-1), dict(x=101), dict(y=-1)):
                self.assertEqual(cleared, read_chances(self.reader, scene, **kwargs))
            template = scene.second.GetMyTemplate()
            aim = template.AbilityToHitCalc
            for obj, field, value in (
                    (scene, "level", -1), (scene, "level", 4), (scene.player, "MissStreak", -1),
                    (scene.player, "MissStreak", 2**30), (scene.player, "GetTeam", lambda: "Alien"),
                    (scene.first, "bRemoved", True), (template, "Hostility", "neutral"),
                    (aim, "bReactionFire", True), (aim, "bGuaranteedHit", True), (aim, "bHitsAreCrits", True),
                    (aim, "bMultiTargetOnly", True), (aim, "Class", "Other"), (aim, "MaxAimAssistScore", 101),
                    (aim, "ReasonableShotMinimumToEnableAimAssist", 60), (aim, "NormalSquadSize", 0)):
                with self.subTest(field=field), patch.object(obj, field, value):
                    self.assertEqual(cleared, read_chances(self.reader, scene))
            for oid in scene.objects:
                with patch.dict(scene.objects, {oid: None}):
                    self.assertEqual(cleared, read_chances(self.reader, scene))

    def test_ordinary_hit_chance(self):
        """Accept both endpoints. Reject inconsistent, hidden, multi-shot and special previews."""
        read = self.reader.OrdinaryHitChance
        for chance in (0, 100):
            self.assertEqual(chance, read(shot_table(chance), chance))
        for chance in (-2, 101):
            self.assertEqual(-1, read(shot_table(chance), chance))
        self.assertEqual(-1, read(shot_table(100), 101))
        self.assertEqual(-1, read(shot_table(80), 79))
        for field, value in (("FinalHitChance", 79), ("HideShotBreakdown", True), ("bIsMultiShot", True),
                             ("MultiShotHitChance", 55), ("SpecialGuaranteedHit", "Guaranteed"),
                             ("SpecialCritLabel", "Special")):
            with self.subTest(field=field):
                table = shot_table(80)
                setattr(table, field, value)
                self.assertEqual(-1, read(table, 80))
        for (index, name), delta in product(enumerate(HIT_RESULTS), (-1, 1)):
            with self.subTest(slot=name, delta=delta):
                table = shot_table(80)
                table.ResultTable[index] += delta
                self.assertEqual(-1, read(table, 80))
        # Invalid entries must not cancel even when the total still equals 100.
        table = shot_table(80)
        table.ResultTable[1:3] = [-1, 1]
        self.assertEqual(-1, read(table, 80))

    def test_table_to_follow_up_choice(self):
        """Feed two displayed 80% shots into 9C. Only the ordinary table permits an estimate."""
        mixed = shot_table(80)
        mixed.ResultTable[:4] = [50, 10, 20, 20]
        for table, expected in ((shot_table(80), 80), (mixed, -1)):
            with self.subTest(slots=table.ResultTable):
                chance = self.reader.OrdinaryHitChance(table, 80)
                self.assertEqual(expected, chance)
                result = self.reader.EstimateFollowUpChoice(
                    4, 4, 0, 0, 0, component(4), chance, component(4), 95, .85, 3.4, 1, 1, -1, -1, -1)
                if expected == -1:
                    self.assertEqual((False, 0, 0, 0), result)
                else:
                    self.assertTrue(result[0])
                    self.assertAlmostEqual(.99, result[1])
                    self.assertAlmostEqual(.68, result[2])
                    self.assertAlmostEqual(6.68, result[3])

    def test_opening_weights(self):
        """Check that the miss and merged armored hits share a single probability scale."""
        rolls = UCArray(["stale"])
        for success, expected in ((75, [(1, 175*75), (2, 100*75), (3, 25*75), (0, 300*25)]),
                                  (100, [(1, 175), (2, 100), (3, 25)]), (0, [(0, 100)])):
            self.reader.BuildOpeningOutcomes(component(3, 1, 25), success, 2, rolls)
            self.assertEqual(expected, [(r.Damage, r.Weight) for r in rolls])
        self.reader.BuildOpeningOutcomes(component(), 80, 0, rolls)
        self.assertEqual([(0, False), (0, True)], [(r.Damage, r.bMiss) for r in rolls])

    def test_valid_follow_up(self):
        """Check endpoints for the X percentage and Y probability independently."""
        valid = self.reader.ValidFollowUp
        self.assertTrue(valid(component(), 0, 1, 4))
        self.assertTrue(valid(component(4), 100, 0, 0))
        self.assertFalse(valid(component(4), 1, 100, 4))
        self.assertFalse(valid(component(4, 4), 1, 1, 4))

    def test_follow_up_score(self):
        """Clamp only the threat factor in the elimination term."""
        for threat, factor in ((0, .6), (1.2, 1.2), (2, 1.5)):
            self.assertAlmostEqual(24 + 65 * factor / 2, self.reader.FollowUpScore(3, .5, threat))

    def test_choose_after_damage(self):
        """Average A's 3 or 5 before deciding. Never pick Y only on A's future low roll."""
        rolls = UCArray([NS(Damage=3, Weight=1), NS(Damage=5, Weight=1)])
        choice = NS()
        # On 4 HP the mean loss is 3.5, with a 50% kill. Ties stay on X.
        for threat_x, threat_y, expected in ((1, 1, (.5, 0, 3.5)), (.6, 1, (0, .5, 3.5)),
                                             (1, 1.5, (0, .5, 3.5))):
            self.assertTrue(self.reader.ChooseAfterDamage(
                4, 4, 0, 0, 0, rolls, 100, .5, 3.5, threat_x, threat_y, choice))
            self.assertEqual(expected, (choice.KillX, choice.KillY, choice.Loss))

        # Either target has 1 HP left. Different grouping of the loss and
        # kill terms or repeated weighting of capped hits can break these ties.
        rolls = UCArray()
        self.reader.BuildHitOutcomes(component(3, 2, 50, 3), 3, rolls)
        for opening, success, threat in ((11, 95, .6), (4, 60, 1)):
            with self.subTest(opening=opening):
                chance = success / 100
                hp = opening + 1
                self.assertTrue(self.reader.ChooseAfterDamage(
                    hp, hp, 0, 0, opening, rolls, success, chance, chance, threat, threat, choice))
                self.assertAlmostEqual(chance, choice.KillX)
                self.assertEqual(0, choice.KillY)
                self.assertAlmostEqual(opening + chance, choice.Loss)

    def test_follow_up_choice_before_one_tick(self):
        """Run Y's single shot and B then A through both UC entry points, including a shield."""
        for target, first, second, y_hp, y_chance, expected in (
                ((4, 4, 0, 0, 0), (component(4), 80), (component(4), 80), 4, 85, (.8, .85, 6.6)),
                ((4, 4, 0, 0, 0), (component(4), 90), (component(4), 95), 4, 85, (.995, .765, 7.04)),
                ((10, 10, 0, 2, 0), (component(4, 1), 75), (component(5, 1), 60), 10, 80, (.15, 0, 4.85)),
                ((4, 4, 2, 2, 2), (component(6), 100), (component(3, pierce=1), 100), 4, 85, (1, 0, 6))):
            with self.subTest(target=target):
                known, kill, loss = self.reader.EstimateSpreadPair(
                    y_hp, y_hp, 0, 0, 0, component(4), y_chance, component(), 0, -1, -1)
                self.assertTrue(known)
                known, *actual = self.reader.EstimateFollowUpChoice(
                    *target, *first, *second, kill, loss, 1, 1, -1, -1, -1)
                self.assertTrue(known)
                for wanted, value in zip(expected, actual, strict=True):
                    self.assertAlmostEqual(wanted, value)

    def test_conditional_follow_up(self):
        """Pass the 9D previews through 9F and 9B to 9E. After a miss A ties on X or prefers Y."""
        with aim_scene(self.reader) as scene:
            chances = read_chances(self.reader, scene)
            self.assertEqual((True, 80, 80, 85, 95, 95), chances)
        _, opening, x_hit, y_hit, x_miss, y_miss = chances
        alternatives = []
        for chance in (y_hit, y_miss):
            known, kill, loss = self.reader.EstimateSpreadPair(
                4, 4, 0, 0, 0, component(4), chance, component(), 0, -1, -1)
            self.assertTrue(known)
            alternatives.append((kill, loss))
        after_hit, after_miss = alternatives
        for damage, x_after_miss, expected in ((4, x_miss, (.99, .68, 6.68)),
                                               (4, 90, (.80, .87, 6.68)),
                                               (0, x_miss, (.19, .68, 3.48))):
            with self.subTest(damage=damage, x_after_miss=x_after_miss):
                known, *actual = self.reader.EstimateConditionalFollowUp(
                    4, 4, 0, 0, 0, component(damage), opening, component(4),
                    x_hit, *after_hit, x_after_miss, *after_miss, 1, 1, -1, -1, -1)
                self.assertTrue(known)
                for wanted, value in zip(expected, actual, strict=True):
                    self.assertAlmostEqual(wanted, value)

    def test_follow_up_choice_work_limit(self):
        """Count paired previews for eight distinct opening hits, a miss and eight replies."""
        pair = Mock(wraps=self.reader.EstimateShotPair)
        with patch.dict(self.reader.ChooseAfterDamage.__globals__, EstimateShotPair=pair):
            known, x, y, loss = self.reader.EstimateConditionalFollowUp(
                100, 100, 0, 0, 1, component(5, 3, 25), 75, component(6, 3, 50, 1), 80,
                0, 0, 60, 0, 0, 1, 1, -1, -1, -1)
        self.assertEqual((True, 0, 0), (known, x, y))
        self.assertAlmostEqual(4.25 * .75 + 6.5 * (.75 * .80 + .25 * .60), loss)
        # Exclude B alone (no second shot) from the pair budget.
        replies = [call.args[7] for call in pair.call_args_list if call.args[7]]
        self.assertCountEqual([80] * 64 + [60] * 8, replies)

    def test_follow_up_choice_rejects_bad_data(self):
        """Reject unknown data before preview, including the unreachable hit or miss variant."""
        estimate = self.reader.EstimateConditionalFollowUp
        good = [4, 4, 0, 0, 0, component(4), 100, component(4), 80, .85, 3.4, 95, .95, 3.8, 1, 1]
        with patch.dict(estimate.__globals__, BuildOpeningOutcomes=Mock(), BuildHitOutcomes=Mock()) as env:
            for index, value in ((0, 0), (1, 3), (2, -1), (3, -1), (4, -1), (5, component(5, 4)),
                                 (6, -1), (7, component(5, 4)), (8, 101), (9, -.1), (9, 1.01),
                                 (10, -1), (11, -1), (12, -.1), (12, 1.01), (13, -1), (14, -1), (15, -1)):
                args = good.copy()
                if 8 <= index <= 10:
                    args[6] = 0
                args[index] = value
                with self.subTest(index=index, value=value):
                    self.assertEqual((False, 0, 0, 0), estimate(*args, 1, 1, 99))
            env["BuildOpeningOutcomes"].assert_not_called()
            env["BuildHitOutcomes"].assert_not_called()


@unittest.skipUnless(os.environ.get("APX_SDK_SOURCE_ROOT"), "requires private WOTC SDK")
class NativeContracts(unittest.TestCase):
    """Check stock aim and regeneration contracts against the supplied WOTC files."""

    def sdk(self, name):
        """Read a local SDK class without distributing its source."""
        root = Path(os.environ["APX_SDK_SOURCE_ROOT"]) / "XComGame" / "Classes"
        return (root / (name + ".uc")).read_text(encoding="cp1252")

    def test_shot_table_layout(self):
        """Keep the public preview fixture in sync with all fixed result slots in WOTC."""
        source = self.sdk("X2TacticalGameRulesetDataStructures")
        enum = re.search(r"enum\s+EAbilityHitResult\s*\{([^}]*)\}", source)
        self.assertIsNotNone(enum)
        self.assertEqual(HIT_RESULTS, tuple(re.findall(r"^\s*eHit_(\w+)", enum[1], re.M)))
        self.assertIn("ResultTable[EAbilityHitResult.EnumCount]", source)

    @unittest.skipUnless(os.environ.get("APX_GAME_CONFIG_ROOT"), "requires private game config")
    def test_player_aim_contract(self):
        """Verify the example modifiers and the two different roles of the base chance in stock UC."""
        from test_unit_config import CONFIG
        root = Path(os.environ["APX_GAME_CONFIG_ROOT"])
        core = CONFIG.IniDocument.read(root / "DefaultGameCore.ini")
        aim = aim_shot(11, 1).GetMyTemplate().AbilityToHitCalc
        for field in ("BaseXComHitChanceModifier", "MissStreakChanceAdjustment",
                      "SoldiersLostXComHitChanceAdjustment", "NormalSquadSize",
                      "ReasonableShotMinimumToEnableAimAssist", "MaxAimAssistScore"):
            expected = getattr(aim, field)
            rows = core.entries("XComGame.X2AbilityToHitCalc_StandardAim", field)
            self.assertEqual(expected if isinstance(expected, list) else [expected],
                             [entry["value"] for entry in rows], field)
        source = self.sdk("X2AbilityToHitCalc_StandardAim")
        roll = function_body(source, "InternalRollForAbilityHit")
        self.assertIn("bRolledResultIsAMiss && CurrentPlayerTeam == eTeam_XCom", roll)
        self.assertIn("RandRoll < ModifiedHitChance", roll)
        update = function_body(self.sdk("XComGameStateContext_Ability"), "AbilityPostActivationUpdates")
        self.assertIn("SourcePlayerState.MissStreak = 0", update)
        self.assertRegex(update, r"ResultContext.CalculatedHitChance\s*>=\s*class'X2AbilityToHitCalc_StandardAim'"
                                 r"\.default\.ReasonableShotMinimumToEnableAimAssist\s*\)\s*\{\s*\+\+SourcePlayerState.MissStreak")

    def test_self_owned_player_turn_begin(self):
        """Follow one stock template through event registration and owner gating."""
        create = function_body(self.sdk("X2Ability_Faceless"), "CreateFacelessInitAbility")
        self.assertIn("Template.AbilityTargetStyle = default.SelfTarget", create)
        self.assertIn("new class'X2Effect_Regeneration'", create)
        self.assertIn("RegenerationEffect.BuildPersistentEffect(1, true, true, false, eGameRule_PlayerTurnBegin)",
                      " ".join(create.split()))
        self.assertIn("RegenerationEffect.HealAmount = default.REGENERATION_HEAL_VALUE", create)
        self.assertIn("Template.AddTargetEffect(RegenerationEffect)", create)
        self.assertNotRegex(create, r"RegenerationEffect\.(EffectTickedFn|ApplyOnTick|TickTriggers|EventToTriggerOnHeal)\b")
        init = function_body(self.sdk("XComGameState_Effect"), "PostCreateInit")
        self.assertRegex(init, r"WatchRule == eGameRule_PlayerTurnBegin\s*\)\s*\{\s*"
                               r"EventMgr.RegisterForEvent\(\s*ThisObj,\s*'PlayerTurnBegun', OnPlayerTurnTicked")
        persistent = self.sdk("X2Effect_Persistent")
        self.assertIn("TurnPlayer.ObjectID == kEffect.ApplyEffectParameters.PlayerStateObjectRef.ObjectID",
                      function_body(persistent, "FullTurnComplete"))
        tick = function_body(persistent, "OnEffectTicked")
        self.assertIn("FullTurnComplete(kNewEffectState, Player)", tick)
        self.assertIn("foreach ApplyOnTick(TickEffect)", tick)
        self.assertIn("EffectTickedFn != none", tick)
        self.assertIn("EffectTickedFn(self,", tick)
        self.assertRegex(self.sdk("XComGameState_Unit"),
                         r"event int GetAssociatedPlayerID\(\)\s*\{\s*return ControllingPlayer.ObjectID;")

    def test_tick_and_cumulative_limit(self):
        """Stock heal amount is bounded by the remaining counter only in the tracked variant."""
        src = self.sdk("X2Effect_Regeneration")
        self.assertIn("EffectTickedFn=RegenerationTicked", src)
        tick = function_body(src, "RegenerationTicked")
        self.assertIn("HealthRegeneratedName != '' && MaxHealAmount > 0", tick)
        self.assertIn("min(HealAmount, (MaxHealAmount - HealthRegenerated.fValue))", tick)
        self.assertIn("AmountToHeal = HealAmount;", tick)
        self.assertIn("NewTargetState.ModifyCurrentStat(estat_HP, AmountToHeal)", tick)
        self.assertIn("TriggerEvent(EventToTriggerOnHeal,", tick)
        self.assertNotRegex(src.split("defaultproperties")[-1], r"\b(ApplyOnTick|TickTriggers|EventToTriggerOnHeal)\b")

    @unittest.skipUnless(os.environ.get("APX_GAME_CONFIG_ROOT"), "requires private game config")
    def test_example_config(self):
        """Confirm the two HP used in the example, never used as a planner constant."""
        ini = Path(os.environ["APX_GAME_CONFIG_ROOT"]) / "DefaultGameData_SoldierSkills.ini"
        self.assertRegex(ini.read_text(encoding="cp1252"),
                         r"(?m)^\[XComGame.X2Ability_Faceless\]\s*REGENERATION_HEAL_VALUE=2\s*$")
