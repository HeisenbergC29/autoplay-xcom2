"""#376 — compare a wounded actor's two sequences, then rescan native targets."""
import os
from pathlib import Path
import re
from types import FunctionType, SimpleNamespace as NS
import unittest
from unittest.mock import Mock

import test_bind_miss_v96 as miss
import test_reload_reserve_v58 as reload
from test_bind_release_attack import effect_template, ref
from test_live_unit_stats import UCArray
from test_routine_contact_budget_v55 import compile_fragment, RouteCandidateArray

from test_ui_gating import CHECKS, CLASSES, function_body


CONTROLLER = (CLASSES / "APX_Controller.uc").read_text()
DECISION = function_body(CONTROLLER, "MakeDecision")


class BindReloadIntegration(unittest.TestCase):
    """Keep the pairwise comparison downstream of the ordinary squad scan."""

    def test_decision_compares_before_final_safety_checks(self):
        """Use a transient alternative for the winner, ahead of the final safety gates."""
        self.assertLess(DECISION.index("if (bMissionMoveAccepted)"), DECISION.index("CompareBindReload("))
        self.assertLess(DECISION.index("CompareBindReload("), DECISION.index("ChooseLastSoldierMove("))


SOURCE = (CLASSES / "APX_BindReload.uc").read_text()
COST = reload.ReloadReserveTests.cost


def adapt(body):
    """Adapt class constants, native out parameters and UC loop syntax only."""
    body = re.sub(r"class'(\w+)'\.(?:static|default)\.", r"\1.", body)
    body = body.replace("class'X2AbilityCost_ActionPoints'", "'ActionPointsCost'")
    body = re.sub(r"class'(\w+)'", r"'\1'", body)
    body = body.replace("for (Index = 0; Index < Known.Length; ++Index)", "for Index in range(Known.Length)")
    body = body.replace("local AvailableTarget Target;", "Target=NS(AdditionalTargets=UCArray());")
    body = body.replace("local GameRulesCache_VisibilityInfo Visibility;", "Visibility=NS();")
    body = body.replace("local array<float> Reaches, Weights;", "Reaches=UCArray(); Weights=UCArray();")
    body = body.replace("local int Retained, Standard;", "Retained=0; Standard=0;")
    body = body.replace("local int Rebuilds, Choice;", "Choice=0;")
    body = body.replace("local XComGameState_Unit Enemy, Selected;", "Selected=none;")
    body = body.replace("local XComGameState_Effect Link;", "Link=NS();")
    body = body.replace("ReloadAP = APX_CombatPlanner.ReadReloadPointCost(",
                        "ReloadAP,Retained,Standard = APX_CombatPlanner.ReadReloadPointCost(")
    body = body.replace("if (ReloadAP < 0 || !APX_ActionEconomy.ProjectAfterAction(Reload, Soldier, Points))",
                        "if (ReloadAP < 0) return false; ok,Points=APX_ActionEconomy.ProjectAfterAction("
                        "Reload, Soldier, Points); if (!ok)")
    body = body.replace("if (!APX_MissionPlanner.ActionPointsAfterBlueMove(Soldier, Points))",
                        "ok,Points=APX_MissionPlanner.ActionPointsAfterBlueMove(Soldier, Points); if (!ok)")
    body = body.replace("bCanReloadAfterMove = APX_ActionEconomy.", "bCanReloadAfterMove,Points = APX_ActionEconomy.")
    body = body.replace("HitChance = Shot.GetShotBreakdown(Target, Breakdown);",
                        "HitChance,Breakdown = Shot.GetShotBreakdown(Target);")
    body = body.replace("Shot.GetDamagePreview(Target.PrimaryTarget, Minimum, Maximum, AllowsShield);",
                        "Minimum,Maximum,AllowsShield=Shot.GetDamagePreview(Target.PrimaryTarget);")
    body = body.replace("ReleaseBonus = APX_CombatPlanner.ScoreBindReleaseAttack(",
                        "ReleaseBonus,MissShare = APX_CombatPlanner.ScoreBindReleaseAttack(")
    return body.replace("Enemy.GetArmorMitigationForUnitFlag(), MissShare);",
                        "Enemy.GetArmorMitigationForUnitFlag());")


def bind_methods(env):
    """Execute every actual planner method plus the final controller's frame check."""
    fields = []
    for kind, names in re.findall(r"^var (\S+) (.*?);", SOURCE, re.M):
        for name in names.split(", "):
            fields.append(name)
            env[name] = {"array<TTile>": UCArray(), "string": "", "bool": False}.get(kind, 0)
    for name, args in re.findall(r"\bfunction\s+\w+\s+(\w+)\(([^)]*)\)", SOURCE, re.S):
        params = ",".join(part.split()[-1] for part in args.split(",") if part.strip())
        body = "global " + ",".join(fields) + ";" + adapt(function_body(SOURCE, name))
        code = compile_fragment(name, params, body, env)
        env[name] = FunctionType(code.__code__, env)
    for name, args in (("IsCurrentAidDecision", "HistoryIndex"),
                       ("CompareBindReload", "Option,Soldier,HistoryIndex,VisibleEnemies,bUrgent")):
        code = compile_fragment(name, args, adapt(function_body(CONTROLLER, name)), env)
        env[name] = FunctionType(code.__code__, env)


def controller(option, actor, action, enemies, **changes):
    """Run MakeDecision capture, native mission ranking, final comparison and replacement."""
    capture = DECISION.rindex("if (bVisibleThreats &&", 0, DECISION.index("class'APX_BindReload'.static.IsCandidate"))
    combat = DECISION[capture:DECISION.index("if (MeleeContactEvidence !=", capture)]
    combat = combat[:combat.rfind("}")].replace("new(self) class'APX_BindReload'", "Option")
    move = DECISION.index("if (bCandidateMove\n            && TraceCandidateMove", capture)
    first = DECISION[move:DECISION.index('if (MissionMoveOutcome != "selected"', move)]
    remember = DECISION.index("if (UnitBindReload != none && bHavePlan", move)
    first += DECISION[remember:DECISION.index("if (LastSoldier == none", remember)]
    end = DECISION.index("if (BindReload != none && bHavePlan")
    last = DECISION[end:DECISION.index("if (LastSoldier != none && bHavePlan", end)]
    env = dict(vars(option), Option=option, APX_BindReload=option, bVisibleThreats=True, bHavePlan=True,
               UnitState=actor, bCandidateMove=True, MissionMovePlanner="mission", iCandidateRoutine=0,
               iCandidateEmergencyRoute=0, bPenalizedMissionMove=False, Score=45, CandidatePath=UCArray([0, 1, 2]),
               DeferredBudgetPrefix=UCArray(), CandidateContactEvidence="evidence", BestLocations=UCArray(),
               CandidateRouteGoal=0, bContactSearch=False, iCandidateFirstBlue=0, TraceCandidateMove=lambda *_: True,
               Action=action, FocusHistoryIndex=42, DelayedThreatEnemies=enemies, bAnyReadyObjective=False,
               bSquadUrgentHealAvailable=False, CivilianMargin=-1, bPatrolActive=False, bFocusedGoal=False,
               bNativeStrikeOnly=False, bRangedFocusGoal=False, PatrolAmbushPlanner=NS(HasActiveStaging=lambda: False),
               RangedTargetID=0, TargetReview=None, TraceCandidateAction=lambda *_: True,
               OtherActor=ref(42), EarlierScore=0, LaterWinner=None)
    env.update(changes)
    env["MoveValue"] = env["Score"]
    body = ('global iCandidateRoutine,iCandidateEmergencyRoute,CandidatePath,CandidateContactEvidence;'
            'bHavePlan=true; UnitBindReload=none; BindReload=none; BestUnit=OtherActor; BestScore=EarlierScore;'
            'BestAction=none; Candidate=Action; TargetIndex=0; Score=35;'
            'BestPath=UCArray(); BestMovePlanner=""; BestMissionContactEvidence=""; bMove=false; bArea=false;'
            + combat + "Score=MoveValue;" + first + "if (LaterWinner != none) BestUnit=LaterWinner;" + last
            + "return (bMove,BestAction,BestScore,BestPath,BestMovePlanner,BestMissionContactEvidence);")
    return compile_fragment("Selection", "", adapt(body), env)()


class BindReloadTests(unittest.TestCase):
    """Exercise the actual stock-contract readers, pair ranking, and next attack scan."""

    def setUp(self):
        """Install two owned actors, one visible link and an ordinary blue route."""
        self.stock = miss.BindMissTests()
        self.stock.setUp()
        self.f = self.stock.fx
        self.s = self.f.attacker
        self.item = self.stock.item
        self.s.stats["eStat_HP"] = 4
        self.s.IsConcealed = Mock(return_value=False)
        self.s.ActionPoints = RouteCandidateArray(["standard", "standard"])
        self.stock.weapon.kind = "weapon"
        self.item.Ammo = 0
        self.item.GetReference = lambda: ref(301)
        self.item.GetClipSize = Mock(return_value=4)
        self.stock.upgrade.FreeReloadCostFn = None
        self.item.GetMyWeaponUpgradeTemplates = lambda: UCArray([self.stock.upgrade])
        self.costs = reload.ReloadReserveTests()
        self.costs.setUp()
        self.reload = self.costs.objects[120]
        self.reload.ObjectID = 121
        self.reload.SourceWeapon = ref(301)
        self.reload.bRemoved = False
        self.reload.GetSourceWeapon = lambda: self.item
        self.reload.CanActivateAbility = Mock(return_value="AA_Success")
        self.action = self.costs.caches[1][0]
        self.action.AbilityObjectRef = ref(121)
        self.f.objects[121] = self.reload
        self.move = NS(AbilityCosts=UCArray([COST(types=("standard", "move"), bMoveCost=True, bConsumeAllPoints=False)]))
        self.f.objects[122] = NS(OwnerStateObject=ref(1), bRemoved=False, GetMyTemplate=lambda: self.move)
        self.install_shot()
        self.install_sustain()
        self.log = []
        self.risks = {10: [10, 10, 10], 11: [25, 18, 8]}
        self.hazards = set()
        self.lane = 0
        self.world = NS(NumRebuilds=2)
        self.blue = True
        self.valid = True
        self.option = self.build_option()

    def install_shot(self):
        """Expose the same empty item, costs and independent native visibility queries."""
        f = self.f
        self.shot_name = "StandardShot"
        self.s.FindAbility = lambda name, item=None: ref({self.shot_name: 120, "StandardMove": 122}.get(name, 0))
        f.defaults.AttackAbilities = UCArray(["StandardShot", "SniperStandardFire"])
        f.ability.GetMyTemplateName = lambda: self.shot_name
        f.ability.IsAbilityFreeAiming = Mock(return_value=False)
        f.ability.IsAbilityInputTriggered = Mock(return_value=True)
        f.ability.CanActivateAbility = Mock(side_effect=lambda *args: "AA_Success" if len(args) == 3
                                            else "AA_CannotAfford_AmmoCost")
        f.tpl.Hostility = "offensive"
        f.tpl.AbilityTargetStyle.ValidatePrimaryTargetOption = Mock(return_value=True)
        f.tpl.CheckTargetConditions = Mock(return_value="AA_Success")
        self.ammo = NS(kind="ammo", Class="X2AbilityCost_Ammo", UseLoadedAmmo=False, iAmmo=1,
                       bFreeCost=False, bConsumeAllAmmo=False)
        f.tpl.AbilityCosts = UCArray([COST(consume_all=True), self.ammo])
        f.rules.VisibilityMgr = NS(GetVisibilityInfo=Mock(side_effect=self.visibility))

    def visibility(self, source, target, info):
        """Expose the current actor's view independently of squad vision."""
        info.bClearLOS = info.bVisibleGameplay = self.valid
        return True

    def install_sustain(self):
        """Install the actual follow-up declaration distinct from the original application."""
        f = self.f
        f.sustain.SustainedAbilityName = "BindSustained"
        f.objects[200].FullTurnsTicked = 0
        self.damage = miss.damage(2, "")
        self.damage.PlusOne, self.damage.Pierce, self.damage.DamageType = 25, -1, "Melee"
        f.enemy.stats["eStat_ArmorPiercing"] = 0
        self.tick = effect_template("X2Effect_ApplyWeaponDamage", DamageTag="", bBypassShields=False,
                                    bAppliesDamage=True, TargetConditions=UCArray(), DamageTypes=UCArray(["ViperCrush"]),
                                    EffectDamageValue=self.damage)
        self.follow = NS(AbilityTargetEffects=UCArray([self.tick]), AbilityMultiTargetStyle=None,
                         AbilityMultiTargetEffects=UCArray())
        f.objects[123] = NS(OwnerStateObject=ref(10), bRemoved=False, GetMyTemplateName=lambda: "BindSustained",
                            GetMyTemplate=lambda: self.follow)
        f.victim.GetArmorMitigationForUnitFlag.return_value = 0
        f.victim.IsImmuneToDamage = Mock(return_value=False)
        f.enemy.FindAbility = lambda name: ref(123 if name == "BindSustained" else 0)

    def build_option(self):
        """Bind production methods to controlled native reads, geometric risk and recorder."""
        f = self.f
        option = NS()
        env = vars(option)
        env.update(f.env)
        env.update(UCArray=UCArray, NS=NS, string=str, XWORLD=self.world, eHostility_Offensive="offensive",
                   X2AbilityCost_ActionPoints=self.costs.env["X2AbilityCost_ActionPoints"],
                   X2AbilityCost_Ammo=lambda cost: cost if cost.kind == "ammo" else None,
                   X2AbilityTarget_Single=lambda style: style, eInterruptionStatus_None=0,
                   X2TacticalGameRulesetDataStructures=NS(InventorySlotIsEquipped=f.env["Equipped"]),
                   MakePoints=RouteCandidateArray, bEnabled=True, DetonationCaptureHistory=f.history,
                   DetonationCaptureFrame=f.frame, DetonationDecisionHistory=-1,
                   MissionRecorder=NS(QueueRoutineOverwatchMarker=lambda kind, data: self.log.append((kind, data))),
                   CanUseMove=Mock(return_value=True), CanUseAction=Mock(return_value=True),
                   HasAmbushStationaryHazard=lambda _: False,
                   APX_AidTiming=NS(IsBlue=lambda *_: self.blue),
                   APX_HazardKnowledge=NS(HasBlockingHazard=lambda _, tile: tile in self.hazards),
                   APX_RepositionPlanner=NS(PoisonExitShotLane=lambda *_: self.lane))
        can_pay, blue = reload.bind_movement_points(env)
        env["APX_MissionPlanner"] = NS(CanAttackWithActionPoints=can_pay, ActionPointsAfterBlueMove=blue,
            HasActiveMissionDeadline=Mock(return_value=False), ShouldEvacuate=lambda _: False,
            HasBleedingSquadmate=lambda _: False, GetVisibleThreats=lambda _, arr: arr.extend(f.visible),
            GetMeleeThreatReaches=lambda _, refs, arr: arr.extend([0] * len(refs)),
            GetThreatWeights=lambda _, refs, arr: arr.extend([1] * len(refs)),
            ThreatRiskAtTile=Mock(side_effect=lambda _, enemy, tile, *_args: self.risks[enemy.ObjectID][tile]))
        env["APX_ActionEconomy"] = NS(ProjectAfterAction=self.costs.helpers["ProjectAfterAction"],
                                     HasVisibleRulerReaction=Mock(return_value=False))
        body = function_body(f.source, "ReadBindReleaseThreshold")
        link = f.bind("ActiveLink", "Attacker,Enemy,Output", body.replace(
            "ActiveBind = EffectState;", "Output.__dict__.update(vars(EffectState));"))
        env["APX_CombatPlanner"] = NS(**vars(f.defaults), IsVisibleHostile=f.env["IsVisibleHostile"],
            ReadBindReleaseThreshold=link, BindSingleHitEffect=f.env["BindSingleHitEffect"],
            ScoreBindReleaseAttack=f.env["ScoreBindReleaseAttack"],
            ReadReloadPointCost=self.costs.helpers["ReadReloadPointCost"])
        bind_methods(env)
        return option

    def decide(self, **changes):
        """Run one real pair selection, returning its movement bit and retained proposal."""
        return controller(self.option, self.s, self.action, self.f.visible, **changes)

    def test_reload_wins_then_fresh_attack(self):
        """An empty cache cannot shoot. Reload wins, then a later valid native shot competes."""
        f = self.f
        f.actions[0].AvailableCode = "AA_CannotAfford_AmmoCost"
        self.assertFalse(f.choose()[0])
        self.assertEqual((False, self.action, 35, [], "", ""), self.decide())
        self.assertEqual((36, 30, 45), (self.option.ReleaseBonus, self.option.MissShare, self.option.RescueValue))
        self.assertEqual("bind_reload", self.log[0][0])
        self.assertIn("reason=release_first choice=1", self.log[0][1])
        self.assertEqual(["standard", "standard"], self.s.ActionPoints)
        self.assertEqual(0, self.item.Ammo)
        self.assertEqual(42, f.index)
        self.reload.GetMyTemplate().BuildNewGameStateFn.assert_not_called()
        self.stock.upgrade.GetBonusAmountFn.assert_not_called()
        f.index += 1
        self.s.ActionPoints.pop()
        self.item.Ammo = 4
        f.actions[0].AvailableCode = "AA_Success"
        ok, action, index, _ = f.choose()
        self.assertTrue(ok)
        self.assertEqual(10, action.AvailableTargets[index].PrimaryTarget.ObjectID)

    def test_another_actor_outscored_reload_before_move_won(self):
        """Reproduce the ordering with a competing actor and the same revealed focus."""
        chosen = self.decide(EarlierScore=41, Score=57, bRangedFocusGoal=True, RangedTargetID=10)
        self.assertEqual((False, self.action, 35, [], "", ""), chosen)
        self.assertEqual("release_first", self.option.Reason)
        self.option = self.build_option()
        self.assertTrue(self.decide(EarlierScore=41, Score=57, bRangedFocusGoal=True, RangedTargetID=11)[0])
        self.assertEqual("different_focus", self.option.Reason)
        self.log.clear()
        self.assertEqual(75, self.decide(EarlierScore=75, Score=57)[2])
        self.assertFalse(self.log)

    def test_native_rescan_loses_target_or_link(self):
        """A missing native slot, target, link, visible contact or legal code cannot inherit the forecast."""
        f = self.f
        self.assertFalse(self.decide()[0])
        f.index += 1
        self.item.Ammo = 4
        self.s.ActionPoints.pop()
        action = f.actions[0]
        action.AvailableCode = "AA_CoolingDown"
        self.assertFalse(f.choose()[0])
        action.AvailableCode = "AA_Success"
        f.visible.pop(0)
        self.assertEqual(1, f.choose()[2])
        f.visible.insert(0, ref(10))
        f.victim.AffectedByEffects.clear()
        self.assertEqual(1, f.choose()[2])
        self.assertEqual(0, f.bonus())
        action.AvailableTargets.clear()
        self.assertFalse(f.choose()[0])

    def test_no_shot_points_sniper_or_all_spent(self):
        """A retained point may be insufficient even when the reload itself was affordable."""
        self.shot_name = "SniperStandardFire"
        self.f.tpl.AbilityCosts[0] = COST(2, consume_all=True, bAddWeaponTypicalCost=True)
        self.assertEqual((True, self.action, 24, [0, 1, 2], "mission", "evidence"), self.decide(Score=24))
        self.assertEqual(1, self.option.AfterReload)
        self.assertEqual("no_shot_ap", self.option.Reason)
        self.f.ability.CanActivateAbility.assert_not_called()
        self.option = self.build_option()
        self.s.ActionPoints.pop()
        self.assertTrue(self.decide(Score=24)[0])
        self.assertEqual(0, self.option.AfterReload)
        self.assertFalse(self.option.bCanReloadAfterMove)

    def test_only_compatible_points_count_in_both_orders(self):
        """A move-only point cannot fire. A third such point can pay for the preceding move."""
        self.s.ActionPoints[:] = ["standard", "move"]
        self.assertTrue(self.decide(Score=20)[0])
        self.assertFalse(self.option.bCanFire)
        self.assertTrue(self.option.bCanReloadAfterMove)
        self.assertFalse(self.option.bCanFireAfterMove)
        self.option = self.build_option()
        self.s.ActionPoints.append("standard")
        self.lane = 1
        self.assertTrue(self.decide(Score=20)[0])
        self.assertTrue(self.option.bCanFireAfterMove)
        self.assertGreater(self.option.CoverValue, self.option.RescueValue)
        self.option = self.build_option()
        self.lane = 0
        self.assertFalse(self.decide()[0])
        self.assertTrue(self.option.bCanFireAfterMove)
        self.assertEqual(["standard", "move", "standard"], self.s.ActionPoints)

    def test_free_and_consume_all_and_wrong_type(self):
        """Free actions still need valid AP, and consume-all leaves no residual shot."""
        costs = self.reload.GetMyTemplate().AbilityCosts
        costs[0] = COST(free=True)
        self.assertFalse(self.decide()[0])
        self.assertEqual(0, self.option.ReloadAP)
        self.assertTrue(self.option.bCanFireAfterMove)
        self.option = self.build_option()
        costs[0] = COST(consume_all=True)
        self.assertTrue(self.decide(Score=20)[0])
        self.assertEqual(2, self.option.ReloadAP)
        self.assertFalse(self.option.bCanFire)
        self.option = self.build_option()
        costs[0] = COST(free=True, types=("other",))
        self.assertFalse(self.decide(Score=20)[0])
        self.assertEqual("unknown_cost", self.option.Reason)

    def test_current_tick_and_pressure_change_decision(self):
        """With unchanged exposure the second full sustain changes the balance."""
        self.f.victim.stats["eStat_HP"] = 6
        self.f.victim.stats["eStat_ShieldHP"] = 2
        self.assertTrue(self.decide(Score=20)[0])
        self.assertEqual(2.25, self.option.TickDamage)
        self.option = self.build_option()
        self.f.objects[200].FullTurnsTicked = 1
        self.assertFalse(self.decide()[0])
        self.assertEqual(4.5, self.option.TickDamage)
        self.assertEqual(8, self.option.VictimHealth)
        self.assertEqual(9, self.option.NextTick(self.damage, 2, 0, 0))
        self.assertEqual(1, self.option.NextTick(self.damage, 0, 1, 0))
        self.assertEqual(2.25, self.option.NextTick(self.damage, 0, 1, 2))
        for bad in (-1, 13):
            self.assertEqual(-1, self.option.NextTick(self.damage, bad, 0, 0))
        self.damage.Spread = 1
        self.assertEqual(-1, self.option.NextTick(self.damage, 1, 0, 0))

    def test_exposed_shooter_can_prefer_cover_despite_lethal_tick(self):
        """A much stronger relief can outweigh a good release forecast at low HP."""
        self.risks[11] = [32, 18, 2]
        self.assertTrue(self.decide(Score=20)[0])
        self.assertAlmostEqual(48, self.option.CoverValue)
        self.assertEqual("cover_first", self.option.Reason)
        self.option = self.build_option()
        self.s.stats["eStat_HP"] = 9
        self.assertFalse(self.decide()[0])

    def test_miss_evidence_affects_pair_without_double_count(self):
        """At fixed geometry only an actual qualifying upgrade changes the decision."""
        self.risks[11] = [30, 18, 8]
        self.stock.upgrade.BonusDamage.Damage = 0
        self.assertTrue(self.decide(Score=20)[0])
        self.assertEqual((24, 0), (self.option.ReleaseBonus, self.option.MissShare))
        self.option = self.build_option()
        self.stock.upgrade.BonusDamage.Damage = 2
        self.assertFalse(self.decide()[0])
        self.assertEqual(36, self.option.ReleaseBonus)
        self.option = self.build_option()
        self.f.enemy.stats["eStat_ShieldHP"] = 4
        self.assertTrue(self.decide()[0])
        self.assertEqual("release_unproven", self.option.Reason)

    def test_conditional_preview_needs_real_shooter_and_target(self):
        """Do not skip non-ammo failures or rely on another soldier's visibility."""
        self.valid = False
        self.assertTrue(self.decide()[0])
        self.assertEqual("shot_conditions", self.option.Reason)
        self.valid = True
        self.f.ability.CanActivateAbility.side_effect = ["AA_CannotAfford_AmmoCost", "AA_CustomNoSuccess"]
        self.assertTrue(self.decide()[0])
        self.f.ability.CanActivateAbility.side_effect = ["AA_CoolingDown"]
        self.assertTrue(self.decide()[0])
        self.f.ability.CanActivateAbility.side_effect = ["AA_CannotAfford_AmmoCost", "AA_Success"]
        self.f.tpl.CheckTargetConditions.return_value = "AA_NotVisible"
        self.assertTrue(self.decide()[0])
        self.assertEqual(0, self.option.ReleaseBonus)

    def test_unhandled_status_or_immunity(self):
        """Refuse alternative damage types, hidden extra effects and non-damage replacements."""
        self.tick.bAppliesDamage = False
        self.assertFalse(self.option.ReadSustain(self.f.enemy, self.f.objects[200]))
        self.tick.bAppliesDamage = True
        self.tick.DamageTypes[0] = "Other"
        self.assertFalse(self.option.ReadSustain(self.f.enemy, self.f.objects[200]))
        self.tick.DamageTypes[0] = "ViperCrush"
        self.follow.AbilityMultiTargetEffects.append(self.tick)
        self.assertFalse(self.option.ReadSustain(self.f.enemy, self.f.objects[200]))

    def test_reload_and_shot_contracts(self):
        """Reject foreign items, unknown charges, duplicate point types and upgrade callbacks."""
        opt, f = self.option, self.f
        self.assertTrue(opt.IsCandidate(self.s, self.action))
        self.assertIs(f.ability, opt.ReadShot(self.s, self.item))
        self.assertFalse(opt.ValidCost(COST(types=("standard", "standard")), False))
        self.assertFalse(opt.ValidCost(COST(), True))
        self.assertFalse(opt.ValidCost(COST(types=("a",) * 17), False))
        self.ammo.iAmmo = 5
        self.assertIsNone(opt.ReadShot(self.s, self.item))
        self.ammo.iAmmo = 1
        f.ability.SourceWeapon = ref(300)
        self.assertIsNone(opt.ReadShot(self.s, self.item))
        f.ability.SourceWeapon = ref(301)
        self.stock.upgrade.FreeReloadCostFn = Mock(side_effect=AssertionError("never spend a free reload"))
        self.assertTrue(self.decide()[0])
        self.assertEqual("unknown_cost", opt.Reason)
        self.stock.upgrade.FreeReloadCostFn.assert_not_called()
        f.tpl.AbilityCosts.append(COST())
        self.assertIsNone(opt.ReadShot(self.s, self.item))

    def test_ordinary_reloads_remain_ordinary(self):
        """Preserve both directions of the existing competition outside this narrow pair."""
        self.item.Ammo = 1
        self.assertFalse(self.decide(Score=20)[0])
        self.item.Ammo = 0
        self.s.stats["eStat_HP"] = 10
        self.assertTrue(self.decide()[0])
        self.assertFalse(self.log)
        self.s.stats["eStat_HP"] = 4
        self.f.enemy.AppliedEffects.clear()
        self.assertFalse(self.decide(Score=20)[0])
        self.assertTrue(self.decide()[0])
        self.assertEqual("no_visible_bind", self.option.Reason)
        self.f.ability.CanActivateAbility.assert_not_called()

    def test_missing_source_and_unknown_tick(self):
        """A detached child or unrecognized follow-up cannot carry over old urgency."""
        f, opt = self.f, self.option
        self.assertIs(f.enemy, opt.FindSource(self.s, f.visible))
        self.assertIsNone(opt.FindSource(self.s, UCArray([ref(11)])))
        f.objects[200].bRemoved = True
        self.assertIsNone(opt.FindSource(self.s, f.visible))
        f.objects[200].bRemoved = False
        f.sustain.SustainedAbilityName = "Other"
        self.assertFalse(opt.ReadSustain(f.enemy, f.objects[200]))
        f.sustain.SustainedAbilityName = "BindSustained"
        f.victim.IsImmuneToDamage.return_value = True
        self.assertFalse(opt.ReadSustain(f.enemy, f.objects[200]))
        self.assertTrue(self.decide()[0])
        self.assertEqual("unsupported_tick", opt.Reason)

    def test_route_and_work_limits(self):
        """Keep movement rejection, route hazards, new threats, budgets and incomplete LOS intact."""
        self.assertFalse(self.decide(Score=20, bCandidateMove=False)[0])
        self.assertEqual("route_unavailable", self.option.Reason)
        self.option.CanUseMove.return_value = False
        self.assertFalse(self.decide()[0])
        self.option.CanUseMove.return_value = True
        self.blue = False
        self.assertTrue(self.decide()[0])
        self.assertEqual("no_blue_route", self.option.Reason)
        self.blue = True
        self.lane = -1
        self.assertTrue(self.decide()[0])
        self.assertEqual("unknown_lane", self.option.Reason)
        self.lane = 1
        self.hazards.add(1)
        self.assertTrue(self.decide()[0])
        self.assertEqual("route_hazard", self.option.Reason)
        self.hazards.clear()
        self.risks[10][1] = 15
        self.assertTrue(self.decide()[0])
        self.assertEqual("route_exposure", self.option.Reason)
        self.option = self.build_option()
        self.f.visible.extend([ref(11)] * 6)
        self.assertTrue(self.decide(CandidatePath=UCArray(range(17)))[0])
        self.assertEqual("route_budget", self.option.Reason)
        self.option.APX_MissionPlanner.ThreatRiskAtTile.assert_not_called()

    def test_objective_and_other_actor_winners_survive(self):
        """Do not rerank a different winner or displace urgent mission or rescue priorities."""
        self.assertTrue(self.decide(LaterWinner=self.f.victim)[0])
        self.assertFalse(self.log)
        for flag in ("bAnyReadyObjective", "bSquadUrgentHealAvailable", "bPatrolActive", "bNativeStrikeOnly"):
            self.assertTrue(self.decide(**{flag: True})[0])
            self.assertEqual("priority", self.option.Reason)
        self.option.APX_MissionPlanner.HasActiveMissionDeadline.return_value = True
        self.assertTrue(self.decide()[0])
        self.assertEqual("priority", self.option.Reason)
        self.f.ability.CanActivateAbility.assert_not_called()

    def test_revalidate_both_and_abort_stale_frame(self):
        """Recheck hard gates on the real frame, never dispatch a stale action."""
        self.option.CanUseAction.side_effect = [True, True, False]
        self.assertTrue(self.decide()[0])
        self.assertEqual("recheck_failed", self.option.Reason)
        self.option = self.build_option()
        self.f.tpl.CheckTargetConditions.side_effect = self.replace_frame
        self.assertIsNone(self.decide())
        self.assertEqual("recheck_failed", self.option.Reason)

    def replace_frame(self, *_):
        """Substitute a different committed state without advancing its index."""
        self.f.frame = object()
        return "AA_Success"


@unittest.skipUnless(os.environ.get("APX_SDK_SOURCE_ROOT"), "requires WOTC SDK")
class BindReloadSDK(unittest.TestCase):
    """Check stock cost, follow-up, timing and preview assumptions against supplied sources."""

    def body(self, filename, method):
        """Return one normalized implementation from the optional SDK."""
        root = CHECKS.find_sdk_root(Path(os.environ["APX_SDK_SOURCE_ROOT"])) / "XComGame/Classes"
        source = (root / (filename + ".uc")).read_text(encoding="latin-1")
        return re.sub(r"\s+", "", function_body(source, method))

    def test_tick_timing_and_declaration(self):
        """The sustain runs after incrementing the full-turn counter and has a dedicated damage value."""
        tick = self.body("X2Effect_Sustained", "OnEffectTicked")
        self.assertLess(tick.index("super.OnEffectTicked("), tick.index("TriggerEvent('FireSustainedAbility'"))
        self.assertIn("++kNewEffectState.FullTurnsTicked", self.body("X2Effect_Persistent", "OnEffectTicked"))
        modifier = self.body("X2Effect_ViperBindSustained", "GetDefendingDamageModifier")
        self.assertIn("AbilityState.GetMyTemplateName()=='BindSustained'", modifier)
        self.assertIn("2**(EffectState.FullTurnsTicked-1)", modifier)
        self.assertIn("PhysicalDamageEffect.EffectDamageValue=class'X2Item_DefaultWeapons'.default.Viper_Bind_BaseDamage",
                      self.body("X2Ability_Viper", "CreateBindSustainedAbility"))

    def test_costs_and_availability(self):
        """The SDK evaluates costs before gathering slots and reads the sniper item's AP requirement."""
        update = self.body("XComGameState_Ability", "UpdateAbilityAvailability")
        self.assertLess(update.index("CanActivateAbility("), update.index("GatherAbilityTargets("))
        check = self.body("XComGameState_Ability", "CanActivateAbility")
        self.assertLess(check.index("if(!bIgnoreCosts)"), check.index("CheckShooterConditions("))
        sniper = self.body("X2Ability_WeaponCommon", "Add_SniperStandardFire")
        self.assertIn("ActionPointCost.bAddWeaponTypicalCost=true", sniper)
        self.assertIn("iTypicalActionCost", self.body("X2AbilityCost_ActionPoints", "GetPointCost"))
        self.assertIn("AA_CannotAfford_AmmoCost", self.body("X2AbilityCost_Ammo", "CanAfford"))
