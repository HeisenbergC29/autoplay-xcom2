"""Exercise the actual last-soldier comparison through MakeDecision with native state doubles."""
import re
from types import FunctionType, SimpleNamespace as NS
import unittest
from unittest.mock import Mock

from test_aid_timing import ref, soldier
from test_live_unit_stats import UCArray
from test_routine_contact_budget_v55 import compile_fragment
from test_ui_gating import CLASSES, function_body
from uc_math import load_uc_function


SOURCE = (CLASSES / 'APX_LastSoldier.uc').read_text()
CONTROLLER = (CLASSES / 'APX_Controller.uc').read_text()
DECISION = function_body(CONTROLLER, 'MakeDecision')
COMBAT = CLASSES / 'APX_CombatPlanner.uc'
MISSION = CLASSES / 'APX_MissionPlanner.uc'


def adapt(body):
    """Adapt UC casts, class constants and native out parameters without changing policy."""
    body = body.replace("foreach \x60XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Member)",
                        "foreach Members(Member)")
    body = re.sub(r"class'(\w+)'\.(?:static|default)\.", r"\1.", body)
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
    return body


def bind(instance):
    """Execute the production comparison on one short-lived object and native controller."""
    env = vars(instance)
    fields = []
    for kind, names in re.findall(r"^var (\S+) (.*?);", SOURCE, re.M):
        for name in names.split(', '):
            fields.append(name)
            env[name] = {'array<TTile>': UCArray(), 'string': ''}.get(kind, 0)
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


def controller_decision(instance, **changes):
    """Run the actual capture and final selection blocks before native dispatch."""
    start = DECISION.index('if (LastSoldier == none')
    capture = DECISION[start:DECISION.index('if (AidTiming != none && bCandidateMove', start)]
    start = DECISION.index('if (LastSoldier != none && bHavePlan')
    choose = DECISION[start:DECISION.index('if (AidTiming != none && bHavePlan', start)]
    capture = capture.replace("new(self) class'APX_LastSoldier'", 'Option')
    body = ('LastSoldier=none; BestPath=UCArray(); BestMovePlanner=""; BestScore=ShotScore;'
            'BestMissionContactEvidence=""; bMove=false; bSelectedRoute=false; bSelectedFirstBlue=false;'
            + capture + choose + 'return (bMove,BestPath,BestScore,BestMovePlanner,BestMissionContactEvidence);')
    values = dict(vars(instance), APX_LastSoldier=instance, Option=instance, bVisibleThreats=True,
                  bCandidateMove=True, bMissionMoveAccepted=False, MissionMovePlanner='mission',
                  iCandidateRoutine=0, iCandidateEmergencyRoute=0, bPenalizedMissionMove=False, Score=16,
                  bPatrolActive=False, UnitState=instance.own, CandidatePath=instance.route,
                  CandidateContactEvidence='route', AreaExits=None, bHavePlan=True, bArea=False, BestUnit=instance.own,
                  BestAction=instance.action, BestTargetIndex=0, ShotScore=37, FocusHistoryIndex=7,
                  DelayedThreatEnemies=instance.visible, bAnyReadyObjective=False, bSquadUrgentHealAvailable=False,
                  CivilianMargin=-1, PatrolAmbushPlanner=NS(HasActiveStaging=lambda: False), bFocusedGoal=False,
                  bNativeStrikeOnly=False, bRangedFocusGoal=False, BestLocations=UCArray())
    values.update(changes)
    return compile_fragment('Controller', '', adapt(body), values)()


class LastSoldierTests(unittest.TestCase):
    """Keep the geometry, native actions and upgrade declarations independently configurable."""

    def setUp(self):
        """One wounded unit, one potential lethal reply and an ordinary blue route."""
        self.own = soldier(1, 10, 1)
        self.own.NumActionPoints = lambda _: self.own.ap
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
        self.combat = NS(BindSingleHitEffect=hit,
                         PreviewDamageAfterArmor=load_uc_function(COMBAT, 'PreviewDamageAfterArmor'),
                         IsVisibleHostile=lambda s, enemy, refs: enemy is not None and enemy is not s)
        self.planner = NS(HasActiveMissionDeadline=lambda: False, HasBleedingSquadmate=lambda _: False,
                          ShouldEvacuate=lambda _: False, HasLegalMove=lambda _: True,
                          ReadDetonationPathAP=compile_fragment('ReadDetonationPathAP', 'Cache,Path,Mobility,MaxAP',
                              function_body(MISSION.read_text(), 'ReadDetonationPathAP'), {}),
                          GetVisibleThreats=lambda s, out: out.extend(self.known),
                          GetMeleeThreatReaches=lambda s, known, out: out.extend([11] * len(known)),
                          GetThreatWeights=lambda s, known, out: out.extend([1] * len(known)),
                          ThreatRiskAtTile=lambda s, e, tile, *args: self.risks[tile],
                          GetMeleeThreatReach=lambda *args: 11, TileDistance=lambda a, b: abs(a-b),
                          PoisonMeleeHit=lambda *args: 4, ExposureRisk=lambda s, tile, *args: self.risks[tile])
        self.flank = NS(EstimateStandingShotDamage=lambda s, e, tile, *args: 4 if tile == 10 else 0,
                        ReadDirectShot=Mock(return_value=1), FindProbeActions=Mock(return_value=True),
                        Assess=Mock(return_value=0))
        self.aid = NS(SawArm=Mock(return_value=False))
        self.aid.IsBlue = compile_fragment('IsBlue', 'Mover,Path', adapt(function_body(
            (CLASSES / 'APX_AidTiming.uc').read_text(), 'IsBlue')).replace(
            'Cache.GetCacheOriginAndMaxCost(Origin, MaxCost);', 'Origin,MaxCost = Cache.GetCacheOriginAndMaxCost();'),
            dict(XGUnit=identity, APX_MissionPlanner=self.planner))
        self.t = NS(NS=NS, Max=max, FMax=max, Clamp=lambda n, lo, hi: max(lo, min(n, hi)),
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
        bind(self.t)
        self.t.Path = self.route
        self.t.TargetID = 50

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

    def test_standard_last_point_and_revealed_only(self):
        """Reject extra, special and unavailable AP, and a concealed actor."""
        for available, standard in ((2, 2), (2, 1), (1, 0), (0, 0)):
            self.own.ap = standard
            self.own.ActionPoints = UCArray(['point'] * available)
            self.assertFalse(self.t.IsAlone(self.own))
        self.own.ap = 1
        self.own.ActionPoints = UCArray(['standard'])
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
            self.assertFalse(self.t.CheckRoute(self.own))
        self.hazards.clear()
        self.risks[16] = 15
        self.assertTrue(self.t.CheckRoute(self.own))
        self.own.tiles.clear()
        self.assertFalse(self.t.CheckRoute(self.own))

    def test_invalid_cached_route_and_missing_threats(self):
        """No current known threats or an unverified route cannot establish survival."""
        for path in ([10], [11, 16], [10, 10], [10] * 32 + [16]):
            self.t.Path = UCArray(path)
            self.assertFalse(self.t.CheckRoute(self.own))
        self.t.Path = self.route
        self.known.clear()
        self.assertFalse(self.t.CheckRoute(self.own))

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
        self.assertTrue(self.t.HasNewExposure(self.own, UCArray(self.known), UCArray([1, 1]), UCArray([1, 1])))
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
                    'bNativeStrikeOnly', 'bRangedFocusGoal'):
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
        for key, value in (('bCandidateMove', False), ('bMissionMoveAccepted', True), ('bPatrolActive', True),
                           ('MissionMovePlanner', 'contact_search'), ('bPenalizedMissionMove', True),
                           ('iCandidateRoutine', 1), ('iCandidateEmergencyRoute', 1), ('Score', 2)):
            self.assertFalse(controller_decision(self.t, **{key: value})[0])
        self.assertEqual([], self.markers)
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
