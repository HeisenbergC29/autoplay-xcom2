"""Exercise the actual last-soldier comparison through MakeDecision with native state doubles."""
from decision_flow import decision_flow
import os
from pathlib import Path
import re
from types import FunctionType, SimpleNamespace as NS
import unittest
from unittest.mock import Mock

import test_reload_reserve_v58 as reload
from test_aid_timing import ref, soldier
from test_live_unit_stats import UCArray
from test_routine_contact_budget_v55 import compile_fragment
from test_ui_gating import CHECKS, CLASSES, function_body
from uc_math import load_uc_function


SOURCE = (CLASSES / 'APX_LastSoldier.uc').read_text()
CONTROLLER = (CLASSES / 'APX_Controller.uc').read_text()
DECISION = decision_flow(CONTROLLER)
COMBAT = CLASSES / 'APX_CombatPlanner.uc'
MISSION = CLASSES / 'APX_MissionPlanner.uc'


def adapt(body):
    """Adapt UC casts, class constants and native out parameters without changing policy."""
    body = body.replace("local string StandingDetail;", 'StandingDetail="";')
    body = body.replace("new(self) class'APX_MeleeReplies'", "NewReplyForecast()")
    body = body.replace("new(self) class'APX_LastSoldier'", "NewStandingPreview()")
    body = body.replace("new class'APX_LastSoldier'", "NewStandingPreview()")
    body = body.replace("local TTile MoveTile;", "MoveTile=None;")
    body = body.replace("foreach \x60XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Member)",
                        "foreach Members(Member)")
    body = re.sub(r"class'(\w+)'\.(?:static|default)\.", r"\1.", body)
    body = body.replace("class'X2AbilityCost_ActionPoints'", "'ActionPointsCost'")
    body = body.replace("foreach Shot.GetMyTemplate().AbilityCosts(Cost)",
                        "for Cost in Shot.GetMyTemplate().AbilityCosts")
    body = body.replace("local int Count;", "Count=0;")
    body = body.replace("local float Risk, Total, Worst;", "Total=0; Worst=0;")
    body = body.replace("if (Enemy == none || Shot == none\n"
                        "        || !APX_MissionPlanner.ActionPointsAfterBlueMove(Soldier, Points)\n"
                        "        || Points.Length != StartingAP - 1)",
                        "if (Enemy == none || Shot == none) return false;"
                        "ok,Points=APX_MissionPlanner.ActionPointsAfterBlueMove(Soldier, Points);"
                        "if (!ok || Points.Length != StartingAP - 1)")
    body = re.sub(r"class'(\w+)'", r"'\1'", body)
    body = body.replace("for (Index = 0; Index < Known.Length; ++Index)", "for Index in range(Known.Length)")
    body = body.replace("Ability.GetDamagePreview(Target.PrimaryTarget, Minimum, Maximum, AllowsShield);",
                        "Minimum,Maximum,AllowsShield=Ability.GetDamagePreview(Target.PrimaryTarget);")
    body = body.replace("local ShotBreakdown Breakdown;", "Breakdown=NS();")
    body = body.replace("local array<float> Reaches, Weights;", "Reaches=UCArray(); Weights=UCArray();")
    body = body.replace("local XComGameState_Ability Strike;", "Strike=NS();")
    body = body.replace("local XComGameState_Ability Move, Shot;", "Move=NS(); Shot=NS();")
    body = body.replace("local TTile FiringTile;", "FiringTile=NS();")
    body = body.replace("local float Cost;", "Cost=0;")
    body = body.replace("local int Geometry, Route, Flags, CoverLevel;", "Flags=0; CoverLevel=0;")
    body = body.replace("local GameRulesCache_Unit Cache;", "Cache=NS();")
    body = body.replace("local int Found, Refills;", "Found=0; Refills=0;")
    body = body.replace("local array<name> AfterBlue, AfterRefill;", "AfterBlue=UCArray(); AfterRefill=UCArray();")
    body = body.replace("local int Retained, Standard;", "Retained=-1; Standard=-1;")
    body = body.replace("if (!APX_MissionPlanner.ActionPointsAfterBlueMove(Soldier, AfterBlue)",
                        "Moved,AfterBlue=APX_MissionPlanner.ActionPointsAfterBlueMove(Soldier, AfterBlue); if (!Moved")
    body = body.replace("ReloadAP = APX_CombatPlanner.ReadReloadPointCost(",
                        "ReloadAP,Retained,Standard=APX_CombatPlanner.ReadReloadPointCost(")
    body = body.replace("local float AlreadyPriced;", "AlreadyPriced=0;")
    body = re.sub(r"if \(!APX_CombatPlanner.HasRequiredMeleePath\((.*?)\)\)",
                  r"Valid,AlreadyPriced,StrikeTile,StrikePath=APX_CombatPlanner.HasRequiredMeleePath(\1); if (!Valid)",
                  body, flags=re.S)
    body = body.replace("APX_CombatPlanner.GetKnownSourceBenefits(",
                        "ReleasedAllies,LinkedEnemies=APX_CombatPlanner.GetKnownSourceBenefits(")
    body = body.replace("local array<StateObjectReference> Known, Others;", "Known=UCArray(); Others=UCArray();")
    body = body.replace("for (Step = 1; Step < Tiles.Length; ++Step)", "for Step in range(1,Tiles.Length)")
    return body


def bind(instance):
    """Execute the production comparison on one short-lived object and native controller."""
    env = vars(instance)
    fields = []
    for kind, names in re.findall(r"^var (\S+) (.*?);", SOURCE, re.M):
        for name in names.split(', '):
            fields.append(name)
            env[name] = {'APX_AidExposure': None, 'array<TTile>': UCArray(), 'array<float>': UCArray(), 'string': '', 'bool': False}.get(kind, 0)
    for name, args in re.findall(r"\bfunction\s+\w+\s+(\w+)\(([^)]*)\)", SOURCE, re.S):
        params = ','.join(part.split()[-1] for part in args.split(',') if part.strip())
        body = 'global ' + ','.join(fields) + ';' + adapt(function_body(SOURCE, name))
        if name == 'IsAlone':
            body = 'bFound=false;' + body
        code = compile_fragment(name, params, body, env)
        env[name] = FunctionType(code.__code__, env)
    for method, params in (
            ('IsCurrentAidDecision', 'HistoryIndex'),
            ('ChooseLastSoldierMove', 'Option,Soldier,Action,TargetIndex,ShotScore,HistoryIndex,VisibleEnemies,bUrgent')):
        body = adapt(function_body(CONTROLLER, method))
        code = compile_fragment(method, params, body, env)
        env[method] = FunctionType(code.__code__, env)


def controller_decision(instance, with_order=False, **changes):
    """Run the actual capture and final selection blocks before native dispatch."""
    start = DECISION.index('LastShotScore = 0.0;')
    before = DECISION[start:DECISION.index('iCandidateRoutine = 0;', start)]
    start = DECISION.index("if (bCandidateMove\n            && TraceCandidateMove", start)
    rank = DECISION[start:DECISION.index('if (MissionMoveOutcome != "selected"', start)]
    start = DECISION.index('if (LastSoldier == none')
    capture = DECISION[start:DECISION.index('if (AidTiming != none && bCandidateMove', start)]
    start = DECISION.index('if (LastSoldier != none && bHavePlan')
    choose = DECISION[start:DECISION.index('if (AidTiming != none && bHavePlan', start)]
    capture = capture.replace("new(self) class'APX_LastSoldier'", 'Option')
    body = ('global iCandidateRoutine,iCandidateEmergencyRoute,CandidatePath,CandidateContactEvidence,Score,BestAction,BestTargetIndex;'
            'BestUnit=UnitState; bHavePlan=true; bArea=false; LastSoldier=none; BestPath=UCArray(); BestMovePlanner=""; BestScore=ShotScore;'
            'BestMissionContactEvidence=""; bMove=false; bSelectedRoute=false; bSelectedFirstBlue=false;'
            + before + rank + capture + 'if (LaterWinner != none) BestUnit=LaterWinner;' + choose
            + 'return (bMove,BestPath,BestScore,BestMovePlanner,BestMissionContactEvidence,BestAction,BestTargetIndex);')
    values = dict(vars(instance), APX_LastSoldier=instance, Option=instance, bVisibleThreats=True, ExplosionSnapshot=None,
                  UnitShots=None, PullView=None,
                  bCandidateMove=True, MissionMovePlanner='mission', MissionMoveDiagnostic='reason=no_legal_move',
                  TraceCandidateMove=lambda *_: True, DeferredBudgetPrefix=UCArray(), LaterWinner=None,
                  CandidateRouteGoal=0, bContactSearch=False, iCandidateFirstBlue=0, RangedTargetID=50,
                  iCandidateRoutine=0, iCandidateEmergencyRoute=0, bPenalizedMissionMove=False, Score=16,
                  bPatrolActive=False, UnitState=instance.own, CandidatePath=instance.route,
                  CandidateContactEvidence='route', AreaExits=None, bHavePlan=True, bArea=False, BestUnit=instance.own,
                  BestAction=instance.action, BestTargetIndex=0, ShotScore=37, FocusHistoryIndex=7,
                  DelayedThreatEnemies=instance.visible, bAnyReadyObjective=False, bSquadUrgentHealAvailable=False,
                  CivilianMargin=-1, PatrolAmbushPlanner=NS(HasActiveStaging=lambda: False), bFocusedGoal=False,
                  bNativeStrikeOnly=False, bRangedFocusGoal=False, BestLocations=UCArray())
    values.update(changes)
    result = compile_fragment('Controller', '', adapt(body), values)()
    return result if with_order or result is None else result[:5]


class LastSoldierTests(unittest.TestCase):
    """Keep the geometry, native actions and upgrade declarations independently configurable."""

    def setUp(self):
        """One wounded unit, one potential lethal reply and an ordinary blue route."""
        self.own = soldier(1, 10, 1)
        self.own.NumActionPoints = lambda kind='standard': self.own.ActionPoints.count(kind)
        self.own.IsConcealed = lambda: False
        self.own.GetCurrentStat = {'hp': 2, 'shield': 0}.__getitem__
        self.own.GetArmorMitigationForUnitFlag = lambda: 0
        self.route = UCArray([10, 13, 16])
        self.own.tiles = [16]
        self.enemy = soldier(50, 2)
        self.enemy.bRemovedFromPlay = False
        self.enemy.IsMeleeOnly = lambda: True
        self.stats = {'hp': 9, 'shield': 0}
        self.enemy.GetCurrentStat = self.stats.__getitem__
        self.enemy.GetArmorMitigationForUnitFlag = lambda: 0
        self.visible = UCArray([ref(50)])
        self.known = [ref(50)]
        self.hit = NS(Class='X2Effect_Shredder', bAppliesDamage=True, bApplyOnHit=True, ApplyChanceFn=None,
                      ApplyChance=0, MinStatContestResult=0, MaxStatContestResult=0, bIgnoreBaseDamage=False,
                      bAllowFreeKill=True, bAllowWeaponUpgrade=True, bIgnoreArmor=False, DamageTag='',
                      EffectDamageValue=NS(Crit=0), IsExplosiveDamage=lambda: False)
        self.aim = NS(Class='X2AbilityToHitCalc_StandardAim', bMeleeAttack=False, bIndirectFire=False,
                      bReactionFire=False, bMultiTargetOnly=False)
        self.template = NS(AbilityTargetStyle=NS(Class='X2AbilityTarget_Single'), AbilityMultiTargetStyle=None,
                           AbilityMultiTargetEffects=UCArray(), AbilityTargetEffects=UCArray([self.hit]),
                           AbilityToHitCalc=self.aim, Hostility='offensive', DamagePreviewFn=None,
                           TargetingMethod=None, bUseThrownGrenadeEffects=False, bUseLaunchedGrenadeEffects=False,
                           bAllowBonusWeaponEffects=True, bAllowFreeFireWeaponUpgrade=True, bAllowAmmoEffects=True)
        self.weapon = NS(BaseDamage=NS(Crit=2), BonusWeaponEffects=UCArray())
        self.upgrades = {}
        self.item = NS(GetMyTemplate=lambda: self.weapon, OwnerStateObject=ref(1), HasLoadedAmmo=lambda: False,
                       GetMyWeaponUpgradeTemplateNames=lambda: UCArray(self.upgrades))
        self.low, self.high, self.chance, self.crit = 3, 5, 85, 10
        self.shot = NS(bRemoved=False, OwnerStateObject=ref(1), GetMyTemplate=lambda: self.template,
                       GetSourceWeapon=lambda: self.item, GetShotBreakdown=self.breakdown,
                       GetDamagePreview=lambda _: (NS(Damage=self.low, Pierce=0), NS(Damage=self.high, Pierce=0), 1))
        self.target = NS(PrimaryTarget=ref(50), AdditionalTargets=UCArray())
        self.action = NS(AvailableCode='AA_Success', bInputTriggered=True, bFreeAim=False, AbilityObjectRef=ref(40),
                         AvailableTargets=UCArray([self.target]))
        self.objects = {1: self.own, 40: self.shot, 50: self.enemy}
        self.risks = {10: 60, 13: 35, 16: 10}
        self.current, self.world = 7, NS(NumRebuilds=1)
        self.hazards, self.markers = set(), []
        self.setup_methods()

    def breakdown(self, target, result):
        """Expose a native roll table with an independent critical-hit entry."""
        self.assertIs(target, self.target)
        result.ResultTable = {'success': self.chance - self.crit, 'crit': self.crit}
        return self.chance

    def setup_methods(self):
        """Bind the real single-hit classifier, AP route check and damage mitigation."""
        identity = lambda value: value
        frame = object()
        history = NS(GetCurrentHistoryIndex=lambda: self.current, GetGameStateFromHistory=lambda _: frame,
                     GetGameStateForObjectID=self.objects.get)
        hit = compile_fragment('BindSingleHitEffect', 'Template',
                               adapt(function_body(COMBAT.read_text(), 'BindSingleHitEffect')),
                               dict(X2Effect_ApplyWeaponDamage=identity))
        self.combat = NS(BindSingleHitEffect=hit, EstimatedKillChance=load_uc_function(COMBAT, 'EstimatedKillChance'),
                         PreviewDamageAfterArmor=load_uc_function(COMBAT, 'PreviewDamageAfterArmor'),
                         IsVisibleHostile=lambda s, enemy, refs: enemy is not None and enemy is not s)
        self.planner = NS(HasActiveMissionDeadline=lambda: False, HasBleedingSquadmate=lambda _: False,
                          ShouldEvacuate=lambda _: False, HasLegalMove=lambda _: True,
                          ReadDetonationPathAP=compile_fragment('ReadDetonationPathAP', 'Cache,Path,Mobility,MaxAP,CacheLimit=0',
                              function_body(MISSION.read_text(), 'ReadDetonationPathAP'), {}),
                          GetVisibleThreats=lambda s, out: out.extend(self.known),
                          GetMeleeThreatReaches=lambda s, known, out: out.extend([11] * len(known)),
                          GetThreatWeights=lambda s, known, out: out.extend([1] * len(known)),
                          ThreatRiskAtTile=lambda s, e, tile, *args: self.risks[tile],
                          GetMeleeThreatReach=lambda *args: 11, TileDistance=lambda a, b: abs(a-b),
                          PoisonMeleeHit=lambda *args: 4, CombinedExposure=lambda total, worst, fraction: worst)
        self.flank = NS(EstimateStandingShotDamage=lambda s, e, tile, *args: 4 if tile == 10 else 0,
                        ReadDirectShot=Mock(return_value=1), FindProbeActions=Mock(return_value=True),
                        Assess=Mock(return_value=0))
        self.aid = NS(SawArm=Mock(return_value=False))
        self.aid.IsBlue = compile_fragment('IsBlue', 'Mover,Path', adapt(function_body(
            (CLASSES / 'APX_AidTiming.uc').read_text(), 'IsBlue')).replace(
            'Cache.GetCacheOriginAndMaxCost(Origin, MaxCost);', 'Origin,MaxCost = Cache.GetCacheOriginAndMaxCost();'),
            dict(XGUnit=identity, APX_MissionPlanner=self.planner, FMin=min))
        self.t = NS(NS=NS, NewReplyForecast=lambda: NS(Evaluate=lambda *_: False),
                    Max=max, Min=min, FMax=max, FMin=min, Left=lambda value, n: value[:n],
                    Mid=lambda text, start, n: text[start:start+n],
                    InStr=lambda text, needle: text.find(needle), Repl=lambda text, old, new: text.replace(old, new),
                    Clamp=lambda n, lo, hi: max(lo, min(n, hi)),
                    FClamp=lambda n, lo, hi: max(lo, min(n, hi)), UCArray=UCArray, string=str, INDEX_NONE=-1,
                    Members=[self.own], own=self.own, action=self.action, visible=self.visible, route=self.route,
                    XCOMHISTORY=history, XWORLD=self.world, DetonationCaptureHistory=history,
                    DetonationCaptureFrame=frame, DetonationDecisionHistory=-1, bEnabled=True,
                    CanUseAction=lambda *args: True, CanUseMove=lambda *args: True,
                    HasAmbushStationaryHazard=lambda _: False, eStat_HP='hp', eStat_ShieldHP='shield',
                    eHit_Success='success', eHit_Crit='crit', eHostility_Offensive='offensive',
                    X2ItemTemplateManager=NS(GetItemTemplateManager=lambda: NS(FindItemTemplate=self.upgrades.get)),
                    APX_SquadPlanner=NS(IsLocalSoldier=lambda s, p: s.IsAlive() and not s.IsIncapacitated()),
                    APX_ActionEconomy=NS(ProjectAfterAction=lambda *args: True,
                                         HasVisibleRulerReaction=lambda *args: False),
                    APX_MissionPlanner=self.planner, APX_AidTiming=self.aid, APX_CombatPlanner=self.combat,
                    APX_HazardKnowledge=NS(HasBlockingHazard=lambda s, tile: tile in self.hazards),
                    APX_RepositionPlanner=NS(ReadNominalMissDamage=lambda *args: 0),
                    APX_MissionRecorder=NS(NominateFlankProbeTile=lambda *args: True),
                    APX_FlankRoute=NS(Read=Mock(return_value=1)), APX_FlankForecast=self.flank,
                    MissionRecorder=NS(QueueRoutineOverwatchMarker=lambda *pair: self.markers.append(pair)))
        for cls in ('XComGameState_Ability', 'XComGameState_Unit', 'X2WeaponTemplate', 'X2AmmoTemplate',
                    'X2WeaponUpgradeTemplate', 'X2AbilityToHitCalc_StandardAim'):
            setattr(self.t, cls, identity)
        self.install_points()
        bind(self.t)
        self.t.Path = self.route
        self.t.TargetID = 50
        self.t.StartingAP = 1
        self.t.RouteStatus = 'qualified'

    def install_points(self):
        """Use production movement spending and attack affordability on typed point copies."""
        self.move_cost = reload.ReloadReserveTests.cost(types=('standard', 'move'),
                                                        bMoveCost=True, bConsumeAllPoints=False)
        self.objects[105] = NS(OwnerStateObject=ref(1), bRemoved=False,
                               GetMyTemplate=lambda: NS(AbilityCosts=UCArray([self.move_cost])))
        self.template.AbilityCosts = UCArray([reload.ReloadReserveTests.cost(consume_all=True)])
        self.t.X2AbilityCost_ActionPoints = lambda obj: obj if getattr(obj, 'kind', '') == 'AP' else None
        self.t.MakePoints = reload.previous.RouteCandidateArray
        self.planner.CanAttackWithActionPoints, self.planner.ActionPointsAfterBlueMove = reload.bind_movement_points(
            vars(self.t))
        cost = function_body((CLASSES / 'APX_BindReload.uc').read_text(), 'ValidCost')
        self.t.APX_BindReload = NS(ValidCost=compile_fragment('ValidCost', 'Cost,bMovement', adapt(cost), vars(self.t)))
        self.t.APX_RepositionPlanner.PoisonExitShotLane = Mock(return_value=1)
        projection = function_body(reload.ECONOMY.read_text(), 'ProjectAfterAction')
        projection = re.sub(r'return (true|false);', r'return (\1,RemainingPoints);', projection)
        self.project = reload.compile_actual('ProjectAfterAction', 'Ability,UnitState,RemainingPoints,bFromRemaining=False',
            projection, dict(vars(self.t), MeetsPointRequirement=load_uc_function(reload.ECONOMY, 'MeetsPointRequirement')))
        self.t.APX_ActionEconomy.ProjectAfterAction = self.project_shot

    def project_shot(self, shot, actor, output):
        """Forward a real projected points array through the UC out parameter."""
        ok, points = self.project(shot, actor, UCArray())
        output[:] = points
        return ok

    def two_points(self, second='standard'):
        """Give the fixture a native two-point turn without changing production state."""
        self.own.ap = 2
        self.own.ActionPoints = UCArray(['standard', second])

    def test_two_points_move_then_native_shot_is_reconsidered(self):
        """A blue escape preserves AP and a lane, but cannot order the next shot."""
        self.two_points()
        self.risks[16] = 37
        self.risks[13] = 39
        self.assertEqual((True, self.route, 16, 'mission', 'route'), controller_decision(self.t))
        self.assertEqual((1, True, 1, 0.35),
                         (self.t.RemainingAP, self.t.bAffordable, self.t.Lane, self.t.RequiredReduction))
        self.t.APX_RepositionPlanner.PoisonExitShotLane.assert_called_once_with(self.own, 16, self.shot, self.enemy)
        self.assertEqual((10, ['standard', 'standard']), (self.own.TileLocation, self.own.ActionPoints))
        self.assertIn('after_move_ap=1', self.markers[0][1])
        self.assertIn('shot_ap_ok=True', self.markers[0][1])
        self.assertIn('lane=1', self.markers[0][1])
        self.action.AvailableCode = 'AA_NoTargets'
        self.assertFalse(self.t.IsShotCandidate(self.own, self.action, 0, self.visible))

    def test_two_points_blocked_or_unknown_lane(self):
        """A blocked line loses the movement discount. Unknown geometry keeps the original shot."""
        for lane, reason in ((0, 'insufficient_relief'), (-1, 'unknown_lane')):
            self.setUp()
            self.two_points()
            self.risks[16] = 37
            self.t.APX_RepositionPlanner.PoisonExitShotLane.return_value = lane
            self.assertFalse(controller_decision(self.t)[0])
            self.assertEqual((reason, lane), (self.t.Reason, self.t.Lane))
        self.setUp()
        self.two_points()
        self.t.APX_RepositionPlanner.PoisonExitShotLane.return_value = 0
        self.assertTrue(controller_decision(self.t)[0])
        self.assertEqual(0.5, self.t.RequiredReduction)

    def test_two_point_sniper_cannot_retain_an_unaffordable_shot(self):
        """Use the declared two-point attack even if the single remaining point is standard."""
        self.two_points()
        self.risks[16] = 37
        self.template.AbilityCosts[0] = reload.ReloadReserveTests.cost(2, consume_all=True, bAddWeaponTypicalCost=True)
        self.assertFalse(controller_decision(self.t)[0])
        self.assertEqual((1, False, -1), (self.t.RemainingAP, self.t.bAffordable, self.t.Lane))
        self.t.APX_RepositionPlanner.PoisonExitShotLane.assert_not_called()
        self.assertEqual('insufficient_relief', self.t.Reason)

    def test_special_ap_retention_depends_on_actual_types(self):
        """Movement consumes its own point first. A spare incompatible point cannot fire."""
        for spare, retained in (('move', True), ('runandgun', True), ('special', False)):
            self.setUp()
            self.two_points(spare)
            self.assertTrue(controller_decision(self.t)[0])
            self.assertEqual(retained, self.t.bAffordable)
            self.assertEqual(['standard', spare], self.own.ActionPoints)
            self.assertEqual(int(retained), self.t.APX_RepositionPlanner.PoisonExitShotLane.call_count)

    def test_unsupported_points_and_free_or_repeatable_shots(self):
        """Skip unknown native costs and preserve a shot that can leave another action."""
        self.two_points()
        self.move_cost.bFreeCost = True
        self.assertFalse(controller_decision(self.t)[0])
        self.assertEqual('unknown_cost', self.t.Reason)
        self.move_cost.bFreeCost = False
        self.template.AbilityCosts.append(NS(kind="other", Class="CustomCost"))
        self.assertFalse(self.t.SupportedCosts(self.own, self.shot))
        self.template.AbilityCosts.pop()
        self.template.AbilityCosts[0] = reload.ReloadReserveTests.cost(types=('standard', 'standard'), consume_all=True)
        self.assertFalse(self.t.SupportedCosts(self.own, self.shot))
        self.template.AbilityCosts[0] = reload.ReloadReserveTests.cost()
        self.assertFalse(controller_decision(self.t)[0])
        self.assertEqual('shot_keeps_ap', self.t.Reason)
        self.template.AbilityCosts[0] = reload.ReloadReserveTests.cost(free=True)
        self.assertFalse(controller_decision(self.t)[0])
        self.assertEqual('shot_keeps_ap', self.t.Reason)

    def test_finish_estimate_counts_crit_only_once(self):
        """Separate the normal and critical buckets even for a critical-only finish."""
        t = self.t
        t.Low, t.High, t.CritBonus, t.FullHit, t.CritChance = 3, 5, 2, 80, 20
        for health, expected in ((3, 0.8), (4, 0.6), (5, 0.4), (6, 2 / 15), (7, 1 / 15), (8, 0)):
            t.TargetHealth = health
            self.assertAlmostEqual(expected, t.EstimateFinish())
        t.CritChance, t.TargetHealth = 100, 5
        self.assertAlmostEqual(0.8, t.EstimateFinish())

    def test_two_points_marginal_kill_vs_credible_kill(self):
        """Maximum damage alone cannot turn a small chance into a protected finish."""
        self.two_points()
        self.stats['hp'], self.chance, self.crit = 5, 30, 0
        self.assertTrue(controller_decision(self.t)[0])
        self.assertAlmostEqual(0.1, self.t.FinishChance)
        self.setUp()
        self.two_points()
        self.stats['hp'], self.chance, self.crit = 3, 50, 0
        self.assertFalse(controller_decision(self.t)[0])
        self.assertEqual('possible_finish', self.t.Reason)
        self.assertAlmostEqual(0.5, self.t.FinishChance)

    def test_winning_move_yields_only_to_a_lost_nominal_finish(self):
        """A displaced sure shot can return for a lone enemy only when the move loses it."""
        for lane, chance, extra, expected in ((0, 100, False, False), (1, 100, False, True),
                                               (0, 99, False, True), (0, 100, True, True)):
            self.setUp()
            self.two_points()
            self.stats['hp'], self.chance, self.crit = 3, chance, 0
            self.t.APX_RepositionPlanner.PoisonExitShotLane.return_value = lane
            if extra:
                self.objects[55] = soldier(55, 24)
                self.known.append(ref(55))
            result = controller_decision(self.t, Score=55)
            self.assertEqual((expected, 55 if expected else 37), (result[0], result[2]))
            self.assertEqual(not expected, self.t.bRestoreShot)
            self.assertTrue(self.t.bMoveWon)
            self.assertEqual([10, 13, 16], self.route)

    def test_focus_and_priority_are_explicit(self):
        """Preserve unrelated focus and time pressure. Allow the same projected target."""
        self.two_points()
        self.assertTrue(controller_decision(self.t, bRangedFocusGoal=True)[0])
        self.assertFalse(controller_decision(self.t, bRangedFocusGoal=True, RangedTargetID=51)[0])
        self.assertEqual('preserve_focus', self.t.Reason)
        self.planner.HasActiveMissionDeadline = lambda: True
        self.assertFalse(controller_decision(self.t)[0])
        self.assertEqual(('priority', 'deadline'), (self.t.Reason, self.t.Priority))
        self.assertTrue(controller_decision(self.t, Score=60)[0])

    def test_planner_rejection_and_bleeding_are_independent(self):
        """Keep native rejection details even when urgent assistance also has priority."""
        self.two_points()
        self.planner.HasBleedingSquadmate = lambda _: True
        diagnostic = 'goal=enemy reason=no_qualified_route samples=8 native_path_rejected=8'
        self.assertFalse(controller_decision(self.t, bCandidateMove=False, MissionMoveDiagnostic=diagnostic)[0])
        marker = self.markers[0][1]
        for field in ('reason=planner_rejected', 'route_status=planner_rejected', 'priority=bleeding',
                      'start_ap=2', 'scan_reason=no_qualified_route', 'native_path_rejected=8'):
            self.assertIn(field, marker)
        self.assertEqual('no_candidate', self.t.ClassifyRoute(False, True, 'x' * 900))
        self.assertEqual(512, len(self.t.ScanEvidence))

    def test_long_scan_preserves_native_rejection_counts(self):
        """Keep rejection evidence even with long optional details before the reason."""
        diagnostic = 'prefix=optional ' * 60 + 'reason=no_qualified_route samples=8 unsafe_path_rejected=8'
        self.assertEqual('planner_rejected', self.t.ClassifyRoute(False, True, diagnostic))
        self.assertEqual('scan_reason=no_qualified_route samples=8 unsafe_path_rejected=8', self.t.ScanEvidence)

    def test_reject_invalid_cost_before_projection(self):
        """Neither unsupported resources nor unlimited type lists may reach a cost callback."""
        self.t.APX_ActionEconomy.ProjectAfterAction = Mock()
        self.template.AbilityCosts[0].AllowedTypes = UCArray([str(n) for n in range(17)])
        self.assertFalse(controller_decision(self.t)[0])
        self.assertEqual('unknown_cost', self.t.Reason)
        self.two_points()
        self.template.AbilityCosts = UCArray([reload.ReloadReserveTests.cost(consume_all=True)] * 9)
        self.assertFalse(controller_decision(self.t)[0])
        self.assertEqual('unknown_cost', self.t.Reason)
        self.t.APX_ActionEconomy.ProjectAfterAction.assert_not_called()

    def test_reused_target_slot_cannot_authorize_a_different_target(self):
        """Recheck the target ID even if the native slot and actor are unchanged."""
        self.t.UnitID = self.own.ObjectID
        self.target.PrimaryTarget = ref(55)
        self.assertFalse(self.t.ChooseLastSoldierMove(self.t, self.own, self.action, 0, 37, 7, self.visible, False))
        self.assertFalse(self.markers)

    def test_ap_gate_and_controller_rejection_are_distinguishable(self):
        """Disclose rejected endpoints and an unsupported AP budget without another path search."""
        self.two_points()
        self.t.CanUseMove = Mock(return_value=False)
        self.assertFalse(controller_decision(self.t)[0])
        self.assertEqual('controller_rejected', self.t.Reason)
        self.own.ActionPoints.append('standard')
        self.assertFalse(controller_decision(self.t)[0])
        self.assertEqual('ap_gate', self.t.Reason)
        self.assertIn('route_status=controller_rejected', self.markers[-1][1])
        self.t.APX_RepositionPlanner.PoisonExitShotLane.assert_not_called()

    def test_new_intermediate_lane_despite_lower_total(self):
        """One new lane at the middle step must veto an otherwise safe endpoint."""
        self.two_points()
        self.known.append(ref(51))
        self.objects[51] = soldier(51, 26)
        self.planner.ThreatRiskAtTile = Mock(side_effect=lambda s, enemy, tile, *args:
            self.risks[tile] if enemy is self.enemy else {10: 2, 13: 9, 16: 0}[tile])
        self.planner.CombinedExposure = load_uc_function(MISSION, 'CombinedExposure')
        self.assertFalse(controller_decision(self.t)[0])
        self.assertEqual('new_exposure', self.t.Reason)
        self.assertEqual(4, self.planner.ThreatRiskAtTile.call_count)

    def test_restore_winning_shot_on_narrow_exposure_loss(self):
        """Reconcile the ordinary controller winner with its newly detected flank cost."""
        for score, expected in ((40.23, False), (60, True)):
            self.setUp()
            self.two_points()
            self.known.append(ref(51))
            self.objects[51] = soldier(51, 26)
            self.planner.ThreatRiskAtTile = lambda _, enemy, tile, *args: (
                self.risks[tile] if enemy is self.enemy else {10: 2, 13: 10, 16: 0}[tile])
            result = controller_decision(self.t, Score=score, ShotScore=34.16)
            self.assertEqual(self.t.Reason, "new_exposure")
            self.assertEqual((result[0], self.t.bRestoreShot), (expected, not expected))
            self.assertEqual(result[2], score if expected else 34.16)

    def test_no_capture_for_another_actor_or_non_enemy(self):
        """A different actor, unavailable target and a disabled user choice must be respected."""
        self.two_points()
        self.assertFalse(controller_decision(self.t, LaterWinner=ref(2))[0])
        self.assertFalse(self.markers)
        self.assertFalse(self.t.IsShotCandidate(self.own, self.action, 1, self.visible))
        self.assertFalse(self.t.IsShotCandidate(self.own, self.action, 0, UCArray()))
        self.template.Hostility = "defensive"
        self.assertFalse(controller_decision(self.t)[0])
        self.assertFalse(self.markers)

    def test_recheck_after_geometry_and_before_restoring_shot(self):
        """A failed final action or world recheck must keep the original ranking."""
        self.two_points()
        self.t.CanUseAction = Mock(side_effect=[True, False])
        self.assertFalse(controller_decision(self.t)[0])
        self.assertEqual('recheck_failed', self.t.Reason)
        self.setUp()
        self.two_points()
        self.stats['hp'], self.chance, self.crit = 3, 100, 0
        self.t.APX_RepositionPlanner.PoisonExitShotLane.side_effect = self.rebuild_world
        self.assertTrue(controller_decision(self.t, Score=50)[0])
        self.assertFalse(self.t.bRestoreShot)
        self.assertEqual('recheck_failed', self.t.Reason)

    def rebuild_world(self, *_):
        """Invalidate the sampled geometry during the read-only preview."""
        self.world.NumRebuilds += 1
        return 0

    def test_decision_end_to_end(self):
        """A losing route can displace a nonlethal shot without a synthetic score increase."""
        self.assertEqual((True, self.route, 16, 'mission', 'route'), controller_decision(self.t))
        kind, details = self.markers[0]
        self.assertEqual('last_soldier', kind)
        for text in ('reason=escape_lethal_reply', 'shot_score=37', 'nominal_max=5', 'hit=85', 'escaped=1',
                     'move_score=16', 'risk_peak=35', 'enemy_readiness=unknown'):
            self.assertIn(text, details)

    def test_only_one_combatant_even_when_teammate_has_no_points(self):
        """A teammate out of AP still rules out last-soldier policy until incapacitated."""
        self.assertTrue(self.t.IsAlone(self.own))
        friend = soldier(2, 20, 0)
        self.t.Members.append(friend)
        self.assertFalse(self.t.IsAlone(self.own))
        self.assertFalse(controller_decision(self.t)[0])
        friend.IsIncapacitated = lambda: True
        self.assertTrue(self.t.IsAlone(self.own))
        self.t.Members.clear()
        self.assertFalse(self.t.IsAlone(self.own))

    def test_two_points_still_leave_one_combatant(self):
        """The roster is independent of the last soldier's action budget."""
        self.own.ap = 2
        self.own.ActionPoints = UCArray(['standard', 'standard'])
        self.assertTrue(self.t.IsAlone(self.own))

    def test_missing_route_is_visible_in_a_shot_decision(self):
        """A missing proposal must not silently look like a considered retreat."""
        self.assertFalse(controller_decision(self.t, bCandidateMove=False)[0])
        self.assertEqual('no_candidate', self.t.Reason)
        self.assertIn('route_status=no_candidate', self.markers[0][1])

    def test_roster_and_point_gate_are_independent(self):
        """One or two with an ordinary point are supported. Concealment excludes the actor."""
        for points, valid in ((['standard'], True), (['standard', 'standard'], True), (['standard', 'move'], True),
                              (['move'], False), (['standard'] * 3, False), ([], False)):
            self.own.ActionPoints = UCArray(points)
            self.assertEqual(valid, self.t.SupportedBudget(self.own))
        self.own.IsConcealed = lambda: True
        self.assertFalse(self.t.IsAlone(self.own))

    def test_armor_and_shields_are_measured_separately(self):
        """Apply stock armor mitigation and the preview's shield flag to the right unit."""
        self.stats['shield'] = 2
        self.enemy.GetArmorMitigationForUnitFlag = lambda: 2
        self.assertTrue(self.t.ReadShot(self.own, self.action, 0, self.visible))
        self.assertEqual((1, 3, 11, 85, 10), (self.t.Low, self.t.High, self.t.TargetHealth,
                                              self.t.FullHit, self.t.CritChance))
        self.hit.bIgnoreArmor = True
        self.assertTrue(self.t.ReadShot(self.own, self.action, 0, self.visible))
        self.assertEqual((3, 5), (self.t.Low, self.t.High))

    def test_unsupported_targets_and_action_points_keep_original_order(self):
        """Reject bad native indices, unavailable, custom, free or multiple-target actions."""
        read = self.t.ReadShot
        for index in (-1, 1):
            self.assertFalse(read(self.own, self.action, index, self.visible))
        self.assertFalse(read(self.own, self.action, 0, UCArray()))
        for obj, attr, value in ((self.action, 'AvailableCode', 'AA_NoTargets'),
                                 (self.action, 'bFreeAim', True), (self.shot, 'OwnerStateObject', ref(2)),
                                 (self.template, 'DamagePreviewFn', object()), (self.aim, 'bMeleeAttack', True),
                                 (self.target, 'AdditionalTargets', UCArray([ref(55)]))):
            old = getattr(obj, attr)
            setattr(obj, attr, value)
            self.assertFalse(read(self.own, self.action, 0, self.visible))
            setattr(obj, attr, old)
        self.t.APX_ActionEconomy.ProjectAfterAction = lambda a, s, points: points.AddItem('standard') is None
        self.assertFalse(read(self.own, self.action, 0, self.visible))

    def test_upgrade_declarations_are_never_rolled(self):
        """A rare trigger increases the required relief without becoming a certain kill."""
        callback = Mock(side_effect=AssertionError('rolled an upgrade'))
        self.upgrades['custom'] = NS(FreeKillChance=10, FreeFireChance=15, FreeKillFn=callback,
                                     FreeFireCostFn=callback, BonusDamage=NS(Tag='', Crit=1))
        self.assertTrue(controller_decision(self.t)[0])
        self.assertEqual((10, 15, 3), (self.t.FreeKill, self.t.FreeFire, self.t.CritBonus))
        self.assertAlmostEqual(0.594, self.t.RequiredReduction)
        callback.assert_not_called()

    def test_unresolved_bonus_keeps_the_shot(self):
        """Unknown upgrades and extra ammo effects never become zero-valued effects."""
        self.upgrades['not_loaded'] = None
        self.assertFalse(self.t.ReadBonuses(self.item, self.shot, self.hit))
        self.upgrades.clear()
        self.item.HasLoadedAmmo = lambda: True
        self.item.GetLoadedAmmoTemplate = lambda _: NS(TargetEffects=UCArray(['conditional']), DamageModifiers=UCArray())
        self.assertFalse(self.t.ReadBonuses(self.item, self.shot, self.hit))

    def test_guaranteed_bonus_is_not_discarded(self):
        """A critical minimum or a declared full refund can change the last action."""
        self.stats['hp'], self.crit, self.chance = 5, 100, 100
        self.assertFalse(controller_decision(self.t)[0])
        self.assertEqual('preserve_bonus', self.t.Reason)
        self.setUp()
        self.upgrades['custom'] = NS(FreeKillFn=None, FreeFireCostFn=Mock(), FreeFireChance=100,
                                     BonusDamage=NS(Tag='', Crit=0))
        self.assertFalse(controller_decision(self.t)[0])
        self.assertEqual('preserve_bonus', self.t.Reason)

    def test_crit_only_counts_if_it_can_finish(self):
        """Keep nominal damage, conditional criticals and action refunds apart."""
        self.t.High, self.t.CritBonus, self.t.CritChance = 5, 2, 40
        self.t.TargetHealth = 8
        self.assertEqual(0.5, self.t.ReliefThreshold())
        self.t.TargetHealth = 7
        self.assertAlmostEqual(0.66, self.t.ReliefThreshold())
        self.t.FreeFire = 100
        self.assertAlmostEqual(0.9, self.t.ReliefThreshold())

    def test_finisher_and_uncertain_damage_range_stay_selected(self):
        """Do not abandon a full-hit finisher, range-based kill or lethal miss floor."""
        for health, chance, miss, reason in ((3, 100, 0, 'nominal_finish'), (4, 85, 0, 'possible_finish'),
                                             (9, 85, 9, 'possible_finish')):
            self.setUp()
            self.stats['hp'], self.chance = health, chance
            self.t.APX_RepositionPlanner.ReadNominalMissDamage = lambda *_: miss
            self.assertEqual((False, [], 37, '', ''), controller_decision(self.t))
            self.assertEqual(reason, self.t.Reason)

    def test_slight_or_unsafe_relief_cannot_displace_attack(self):
        """Veto an unsafe intermediate step, a hazard and a modest endpoint gain."""
        for middle, end, hazards in ((61, 8, ()), (30, 8, (13,)), (22, 8, (16,)), (40, 31, ())):
            self.risks.update({13: middle, 16: end})
            self.hazards = set(hazards)
            self.t.PeakRisk = 0
            self.assertFalse(self.t.CheckRoute(self.own, self.action) and self.t.HasRelief())
        self.hazards.clear()
        self.risks[16] = 15
        self.assertTrue(self.t.CheckRoute(self.own, self.action))
        self.assertTrue(self.t.HasRelief())
        self.own.tiles.clear()
        self.assertFalse(self.t.CheckRoute(self.own, self.action))

    def test_invalid_cached_route_and_missing_threats(self):
        """No current known threats or an unverified route cannot establish survival."""
        for path in ([10], [11, 16], [10, 10], [10] * 32 + [16]):
            self.t.Path = UCArray(path)
            self.assertFalse(self.t.CheckRoute(self.own, self.action))
        self.t.Path = self.route
        self.known.clear()
        self.assertFalse(self.t.CheckRoute(self.own, self.action))

    def test_melee_reach_has_to_be_crossed(self):
        """A large numerical gain inside the same attack envelope is insufficient."""
        for reach, expected in ((-1, -1), (7, 0), (8, 1), (13, 1), (14, -2)):
            self.planner.GetMeleeThreatReach = lambda *args: reach
            self.assertEqual(expected, self.t.ReplyChange(self.own, self.enemy, 16, 7, self.visible))
        self.assertFalse(controller_decision(self.t)[0])
        self.assertEqual('reply_remains', self.t.Reason)

    def test_aggregate_improvement_cannot_hide_a_new_exposed_direction(self):
        """Known contacts can veto a move without revealing extra attackers or earning escape credit."""
        self.known.append(ref(51))
        self.objects[51] = soldier(51, 26)
        self.planner.ThreatRiskAtTile = lambda s, e, tile, *args: self.risks[tile] if e is self.enemy else tile
        self.assertEqual(60, self.t.StepExposure(self.own, 0, UCArray(self.known), UCArray([1, 1]), UCArray([1, 1])))
        self.assertLess(self.t.StepExposure(self.own, 1, UCArray(self.known), UCArray([1, 1]), UCArray([1, 1])), 0)
        self.assertFalse(controller_decision(self.t)[0])
        self.assertEqual('new_exposure', self.t.Reason)
        self.assertEqual(0, self.t.Escaped)

    def test_no_lethal_response_to_remove(self):
        """Damage below current HP plus shields gives no special escape priority."""
        self.own.GetCurrentStat = {'hp': 2, 'shield': 3}.__getitem__
        self.assertFalse(controller_decision(self.t)[0])
        self.assertEqual('no_lethal_reply_removed', self.t.Reason)

    def test_remaining_second_lane_vetoes_retreat(self):
        """Removing melee pressure cannot cancel a different lethal standing shot."""
        other = self.objects[51] = soldier(51, 20)
        other.IsMeleeOnly = lambda: False
        other.bRemovedFromPlay = False
        self.visible.append(ref(51))
        self.known.append(ref(51))
        self.flank.EstimateStandingShotDamage = lambda *args: 4
        self.t.Health = 2
        for order in (self.visible, UCArray(reversed(self.visible))):
            self.assertFalse(self.t.CheckReplies(self.own, 7, order))
            self.assertEqual('reply_remains', self.t.Reason)

    def test_flank_requires_a_legal_followup(self):
        """A visible lateral line is actionable only with the route and remaining AP."""
        self.enemy.IsMeleeOnly = lambda: False
        self.t.Health = 2
        for status, expected in ((1, -2), (-1, -1), (0, 1)):
            self.flank.Assess.return_value = status
            self.assertEqual(expected, self.t.ReplyChange(self.own, self.enemy, 16, 7, self.visible))
            self.assertEqual((1, 1), self.flank.Assess.call_args.args[9:11])
        self.flank.ReadDirectShot.return_value = 0
        self.t.APX_FlankRoute.Read.reset_mock()
        self.assertEqual(0, self.t.AdjacentReply(self.own, self.enemy, 16, 7, self.visible))
        self.t.APX_FlankRoute.Read.assert_not_called()

    def test_standing_shot_and_observed_arm(self):
        """A lost firing lane helps unless observed movement fire or missing evidence intervenes."""
        self.enemy.IsMeleeOnly = lambda: False
        self.assertTrue(controller_decision(self.t)[0])
        self.aid.SawArm.return_value = True
        self.assertFalse(controller_decision(self.t)[0])
        self.assertEqual('observed_reaction', self.t.Reason)
        self.flank.EstimateStandingShotDamage = lambda *args: -1
        self.assertFalse(controller_decision(self.t)[0])
        self.assertEqual('unknown_reply', self.t.Reason)

    def test_priority_and_emergencies_end_to_end(self):
        """Ready objectives, timed goals, civilian urgency and rescue keep existing priorities."""
        for key in ('bAnyReadyObjective', 'bSquadUrgentHealAvailable', 'CivilianMargin', 'bFocusedGoal',
                    'bNativeStrikeOnly'):
            self.assertFalse(controller_decision(self.t, **{key: True})[0])
            self.assertEqual('priority', self.t.Reason)
        for method in ('HasActiveMissionDeadline', 'ShouldEvacuate', 'HasBleedingSquadmate'):
            setattr(self.planner, method, lambda *_: True)
            self.assertFalse(self.t.PreferMove(self.own, self.action, 0, 7, self.visible, False))
            self.assertEqual('priority', self.t.Reason)
            setattr(self.planner, method, lambda *_: False)
        self.t.DetonationDecisionHistory = 7
        self.assertFalse(controller_decision(self.t)[0])

    def test_only_retained_ordinary_losing_routes_compete(self):
        """Prevent capture of another planner's route, rejected visits and emergency moves."""
        for key, value in (('bCandidateMove', False), ('bPatrolActive', True),
                           ('MissionMovePlanner', 'contact_search'), ('bPenalizedMissionMove', True),
                           ('iCandidateRoutine', 1), ('iCandidateEmergencyRoute', 1), ('Score', 2)):
            self.assertFalse(controller_decision(self.t, **{key: value})[0])
        self.assertEqual(7, len(self.markers))
        self.assertIn('route_status=ineligible_route', self.markers[-1][1])
        self.t.CanUseMove = Mock(side_effect=[True, False])
        self.assertFalse(controller_decision(self.t)[0])
        self.assertEqual('recheck_failed', self.t.Reason)

    def test_manual_off_and_epoch_change_abort(self):
        """A manual stop or history change must abort dispatch even when the comparison helped."""
        self.t.bEnabled = False
        self.assertIsNone(controller_decision(self.t))
        self.t.bEnabled = True
        self.t.UnitID = 1
        self.current = 8
        self.assertFalse(self.t.ChooseLastSoldierMove(self.t, self.own, self.action, 0, 37, 7, self.visible, False))
        self.current = 7
        self.t.CanUseMove = lambda *_: self.change_history()
        self.assertIsNone(controller_decision(self.t))

    def change_history(self):
        """Advance the native timeline before the last recheck."""
        self.current += 1
        return True


@unittest.skipUnless(os.environ.get("APX_SDK_SOURCE_ROOT"), "requires WOTC SDK")
class LastSoldierSDK(unittest.TestCase):
    """Check assumptions that cannot be established by the simulated rules cache."""

    def source(self, name):
        """Read a stock class from the optional private SDK tree."""
        root = CHECKS.find_sdk_root(Path(os.environ["APX_SDK_SOURCE_ROOT"])) / "XComGame/Classes"
        return (root / (name + ".uc")).read_text(encoding="latin-1")

    def test_move_spends_specific_points_before_standard(self):
        """The unit counts typed AP. Movement spends a specific type first and charges cost increases."""
        count = function_body(self.source("XComGameState_Unit"), "NumActionPoints")
        self.assertIn("InternalNumActionPoints(ActionPoints, Type)", count)
        move = function_body(self.source("X2Ability_DefaultAbilitySet"), "AddStandardMoveAbility")
        self.assertIn("ActionPointCost.bMoveCost = true", move)
        self.assertIn("default.MoveActionPoint", move)
        self.assertIn("default.RunAndGunActionPoint", move)
        apply = re.sub(r"\s+", "", function_body(self.source("X2AbilityCost_ActionPoints"), "ApplyCost"))
        self.assertLess(apply.index("iPointsToTake=1"), apply.index("CostIncreases[i]<=FarthestTile"))
        self.assertLess(apply.index("i=AllowedTypes.Length-1"), apply.index("j=ModifiedUnitState.ActionPoints.Length-1"))
        self.assertIn("ModifiedUnitState.ActionPoints[j]==AllowedTypes[i]", apply)

    def test_weapon_cost_and_remote_target_are_distinct(self):
        """An affordable weapon cost still needs the native remote targeting query."""
        sniper = function_body(self.source("X2Ability_WeaponCommon"), "Add_SniperStandardFire")
        self.assertIn("ActionPointCost.bAddWeaponTypicalCost", sniper)
        points = function_body(self.source("X2AbilityCost_ActionPoints"), "GetPointCost")
        self.assertIn("iTypicalActionCost", points)
        target = self.source("X2AbilityTarget_Single")
        self.assertIn("native function bool ValidatePrimaryTargetOptionFromRemoteLocation(", target)
        self.assertIn("const out TTile RemoteTile", target)
