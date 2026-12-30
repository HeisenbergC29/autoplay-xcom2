"""Execute the real Aid Protocol comparison and controller choice with native-state doubles."""
from decision_flow import decision_flow
from itertools import permutations
import re
from types import FunctionType, SimpleNamespace as NS
import unittest
from unittest.mock import Mock

from test_live_unit_stats import UCArray
from test_routine_contact_budget_v55 import compile_fragment
from test_routine_overwatch_evidence import History, ability, compile_reader, rule
from test_ui_gating import CLASSES, function_body
from uc_math import load_uc_function

SOURCE = (CLASSES / "APX_AidTiming.uc").read_text(encoding="utf-8-sig")
CONTROLLER = (CLASSES / "APX_Controller.uc").read_text(encoding="utf-8-sig")
COMBAT = CLASSES / "APX_CombatPlanner.uc"
DECISION = decision_flow(CONTROLLER)
FIELDS = "Routes Contacts PossibleReactions RemainingPairs OtherIndex OtherID CooldownTurns DefenseBonus " \
         "PointCost OtherValue OriginRisk EndRisk TransitRisk OtherBasis Reaction Reason " \
         "UnknownMobility PossibleCover ProjectedValue Exposure OriginControl EndControl OtherControl OriginGun EndGun " \
         "OriginPullID OriginBindID OtherPullID OtherBindID EndPullID EndBindID bRouteCompared OriginLanding EndLanding OtherLanding " \
         "Driver Caster CastID CastSlot TravelerID StationaryFocusID AttackID AttackTargetID AttackValue AfterCast AfterShot " \
         "bCastBlocksMove bShotBlocksMove ReactionLanes"
OUTPUTS = "BestUnit,BestTargetIndex,BestScore,BestPath,BestMissionContactEvidence"


def ref(number):
    """Build a stable native object reference."""
    return NS(ObjectID=number)


def expose(body, fields):
    """Carry scalar out arguments back to the caller with each actual return."""
    return re.sub(r"return ([^;]+);", rf"return (\1,{fields});", body)


def bind(timing):
    """Bind the production methods to one UC instance, translating casts, loops and out parameters."""
    env = vars(timing)
    defaults = {
        "RememberMove": "Route = NS();",
        "DefenseMode": "bAttack=false; bAimed=false; bUnknown=false;",
        "SawArm": "bObserved=false;",
        "InstalledDefense": "bPersistent=false;",
        "MoveRejected": "UnitCache=NS();",
        "RiskAt": "Total=0; Worst=0;",
        "ReadRoute": "Visibility=NS();",
        "FindOther": "Basis='';",
        "ApplyAidTiming": "Alternative=none; ProposedScore=0; ProposedEvidence='';",
    }
    source = SOURCE + "\n" + "\n".join(
        "function bool " + method + "(" + args + ") {" + function_body(CONTROLLER, method) + "}"
        for method, args in (
            ("IsCurrentAidDecision", "HistoryIndex"),
            ("ApplyAidTiming", "Timing,HistoryIndex,VisibleEnemies,BestUnit,BestAction,BestTargetIndex,"
                               "BestScore,BestPath,BestMissionContactEvidence")))
    for name, params in re.findall(r"\bfunction\s+(?:\w+\s+)?(\w+)\s*\(([^)]*)\)\s*\{", source, re.S):
        args = ",".join(part.split()[-1] for part in params.split(",") if part.strip())
        body = function_body(source, name)
        body = re.sub(r"class'(\w+)'\.(?:static|default)\.", r"\1.", body)
        body = re.sub(r"class'(\w+)'", r"'\1'", body)
        body = body.replace("for (Cursor = HistoryIndex; Cursor > 0 && Cursor > HistoryIndex - 256; --Cursor)",
                            "for Cursor in range(HistoryIndex, max(0,HistoryIndex-256), -1)")
        body = body.replace("for (Index = 0; Index < Action.AvailableTargets.Length; ++Index)",
                            "for Index in range(Action.AvailableTargets.Length)")
        # A completed UC for-loop leaves Rank at Length, including on an empty list.
        body = re.sub(r"for \(Rank = 0; Rank < Ordered.Length; \+\+Rank\)\s*\{",
                      "for Rank in range(Ordered.Length+1) { if (Rank == Ordered.Length) break;", body)
        body = body.replace("Ordered.InsertItem(", "Ordered.insert(")
        body = body.replace("Cache.GetCacheOriginAndMaxCost(Origin, MaxCost);",
                            "Origin,MaxCost = Cache.GetCacheOriginAndMaxCost();")
        if name == "ReadRetainedMove":
            body = expose(body.replace("Path = Routes[Index].Path;", "Path = UCArray(Routes[Index].Path);"),
                          "Path,Score")
        if name == "RemainingRisk":
            body = expose(body, "Basis")
        if name == "FindOther":
            body = body.replace("Risk = RemainingRisk(", "Risk,Basis = RemainingRisk(")
        if name == "ReadSequence":
            body = body.replace("Points = CastPoints;", "Points = UCArray(CastPoints);")
            body = re.sub(r"if \(!APX_ActionEconomy.GetRetainedAttack\((.*?)\)\)",
                          r"found,AttackID,AttackTargetID,AttackValue=APX_ActionEconomy.GetRetainedAttack(\1); if (!found)",
                          body,flags=re.S)
        if name == "Compare":
            body = expose(body, "ProposedPath,ProposedScore,ProposedEvidence")
        if name == "ApplyAidTiming":
            body = body.replace("Choice = Timing.Compare(",
                                "Choice,ProposedPath,ProposedScore,ProposedEvidence = Timing.Compare(")
            body = expose(body, OUTPUTS)
        body = "global " + FIELDS.replace(" ", ",") + ";" + defaults.get(name, "") + body
        fn = compile_fragment(name, args, body, env)
        env[name] = FunctionType(fn.__code__, env)


def soldier(number, tile, points=2):
    """Give a squadmate a reachable blue destination without predicting a future action."""
    s = NS(ObjectID=number, TileLocation=tile, hp=8, ap=points, upgrade=False,
           ActionPoints=UCArray(["standard"] * points), GetAssociatedPlayerID=lambda: 1,
           GetMaxStat=lambda _: 8, IsFriendlyUnit=lambda _: True, IsCivilian=lambda: False,
           IsAlive=lambda: True, IsIncapacitated=lambda: False, GetMyTemplate=lambda: NS(bIsCosmetic=False),
           IsUnitAffectedByEffectName=lambda _: False)
    s.GetUnitAffectedByEffectState = lambda _: None
    s.GetCurrentStat = lambda _: s.hp
    s.GetReference = lambda: ref(number)
    s.FindAbility = lambda _: ref(105)
    s.IsAbleToAct = lambda: s.ap > 0
    s.HasSoldierAbility = lambda _: s.upgrade
    s.NumActionPointsForMoving = lambda: s.ap
    s.tiles = [tile + 1]
    s.cache = NS(UpdateTileCacheIfNeeded=Mock(), GetCacheOriginAndMaxCost=lambda: (s.TileLocation, 12),
                 GetAllPathableTiles=lambda tiles, limit, floor: tiles.extend(s.tiles),
                 IsTileReachable=lambda dest: dest in s.tiles, GetPathCostToTile=lambda dest: 4)
    s.GetVisualizer = lambda: NS(m_kReachableTilesCache=s.cache, GetMobility=lambda: 12)
    return s


class AidCompilerContract(unittest.TestCase):
    """Check UnrealScript types and reference arguments erased by the Python adapter."""

    def test_can_wait_returns_bool(self):
        """A predicate used in Compare must declare its result before returning false."""
        signature, = re.findall(r"(?im)^\s*function\b[^\n]*\bCanWait\s*\(", SOURCE)
        self.assertRegex(signature, r"(?i)\bfunction\s+bool\s+CanWait\s*\(")

    def test_path_readers_share_an_addressable_copy(self):
        """Both const out readers need a local path, independent of dynamic array storage."""
        body = function_body(SOURCE, "Compare")
        paths = set()
        for reader in ("IsBlue", "ReadRoute"):
            with self.subTest(reader=reader):
                argument, = re.findall(rf"\b{reader}\s*\(\s*Mover\s*,\s*([^,)]+)", body)
                self.assertRegex(argument.strip(), r"^\w+$")
                name = re.escape(argument.strip())
                before = body[:body.index(reader)]
                self.assertRegex(before, rf"\blocal\s+array<TTile>\s+{name}\s*;")
                self.assertRegex(before, rf"\b{name}\s*=\s*Routes\[RouteIndex\]\.Path\s*;")
                paths.add(name)
        self.assertEqual(1, len(paths))


class AidChoice(unittest.TestCase):
    """Cross native orders, visible history, the aid scorer and the controller replacement gate."""

    def setUp(self):
        """Install a legal cast on a soldier moving from an open tile to full cover."""
        self.h = History()
        self.h.add(rule("end"))
        self.h.add(rule("begin"))
        self.source = soldier(11, 0)
        self.mover = soldier(12, 10)
        self.other = soldier(13, 20, 0)
        self.enemy = NS(ObjectID=50, TileLocation=50, IsMeleeOnly=lambda: False, bRemovedFromPlay=False,
                        Abilities=UCArray([ref(51)]))
        self.aim = NS(Class="X2AbilityToHitCalc_StandardAim", bGuaranteedHit=False, bIndirectFire=False,
                      bMultiTargetOnly=False, bReactionFire=False)
        self.shot = NS(AbilityToHitCalc=self.aim, bIsPassive=False, Hostility="offensive")
        self.effect = NS(Class="X2Effect_AidProtocol", EffectName="AidProtocol", WatchRule="begin",
                         iNumTurns=1, bInfiniteDuration=False, bCanTickEveryAction=False,
                         bRemoveWhenTargetConcealmentBroken=False)
        self.template = NS(AbilityCosts=UCArray([1]), AbilityTargetEffects=UCArray([self.effect]),
                           AbilityCooldown=NS(Class="X2AbilityCooldown_AidProtocol", iNumTurns=2),
                           AbilityTargetStyle=NS(Class="X2AbilityTarget_Single"))
        self.aid = NS(GetMyTemplateName=lambda: "AidProtocol", GetMyTemplate=lambda: self.template,
                      GetSourceWeapon=lambda: NS(GetMyTemplate=lambda: NS(AidProtocolBonus=10)))
        self.objects = {11: self.source, 12: self.mover, 13: self.other, 50: self.enemy, 99: self.aid,
                        51: NS(bRemoved=False, OwnerStateObject=ref(50), GetMyTemplate=lambda: self.shot)}
        self.visible = UCArray([ref(50)])
        self.h.GetGameStateForObjectID = self.objects.get
        self.exposed = {0: 0, 10: 30, 11: 3, 20: 24, 21: 25, 30: 22}
        self.sight = {30, 11}
        self.before = {1, 2}
        self.records = []
        self.action = NS(AbilityObjectRef=ref(99), AvailableTargets=UCArray([NS(PrimaryTarget=ref(12))]))
        self.allowed = {0, 1, 2}
        self.move_actions = []
        self.route_ok = True
        self.ruler = False
        self.hazard = set()
        self.setup_methods()

    def setup_methods(self):
        """Supply geometry and state only, keeping real scoring, order and history branches."""
        evidence = compile_reader(self.h)
        combat = NS(ScoreAidDefense=load_uc_function(COMBAT, "ScoreAidDefense"),
                    IsVisibleHostile=lambda source, enemy, refs: enemy is self.enemy)
        mission = CLASSES / "APX_MissionPlanner.uc"
        risk = lambda who, enemy, tile: self.exposed.get(tile, 30)
        planner = NS(AidGunValue=lambda *_:0, HasLegalMove=lambda s: self.route_ok, ThreatRiskAtTile=risk,
                     CombinedExposure=load_uc_function(mission, "CombinedExposure"),
                     ActionPointsAfterBlueMove=self.project, CanAttackWithActionPoints=lambda a, s, p: len(p) > 0)
        cost = function_body(mission.read_text(encoding="utf-8-sig"), "ReadDetonationPathAP")
        planner.ReadDetonationPathAP = compile_fragment("ReadDetonationPathAP", "Cache,Path,Mobility,MaxAP,CacheLimit=0", cost, {})
        economy = NS(ProjectAfterAction=lambda a, s, points: self.project(s, points),
                     GetRetainedAttack=lambda *_: (False,0,0,0),
                     PreparationSequenceScore=load_uc_function(CLASSES/"APX_ActionEconomy.uc","PreparationSequenceScore"),
                     HasVisibleRulerReaction=lambda *_: self.ruler, ScoreWithRetainedAttack=lambda s, a, value, *_: value)
        self.t = NS(NS=NS, UCArray=UCArray, string=str, INDEX_NONE=-1, FMin=min, FMax=max, eStat_HP="hp",
                    eHit_Success="success", eHostility_Offensive="offensive", bEnabled=True,
                    XCOMHISTORY=self.h, DetonationCaptureHistory=self.h, DetonationCaptureFrame=self.h.frames[-1],
                    XComGameState_Unit=lambda x: x, XComGameState_Ability=lambda x: x, XGUnit=lambda x: x,
                    X2CharacterTemplateManager=NS(StandardActionPoint="standard"),
                    XComGameStateContext_Ability=evidence["XComGameStateContext_Ability"],
                    XComGameStateContext_TacticalGameRule=evidence["XComGameStateContext_TacticalGameRule"],
                    X2AbilityToHitCalc_StandardAim=lambda x: x, X2GremlinTemplate=lambda x: x,
                    eGameRule_PlayerTurnBegin="begin", eGameRule_PlayerTurnEnd="end",
                    eInterruptionStatus_Interrupt="interrupt", APX_CombatPlanner=combat,
                    APX_MissionPlanner=planner, APX_ActionEconomy=economy, APX_AidExposure=NS(Capture=lambda *_:None),
                    APX_RoutineOverwatchEvidence=NS(**{k: evidence[k] for k in ("ArmFamily", "ReactionFamily")}),
                    X2TacticalVisibilityHelpers=NS(GetAllVisibleEnemiesForPlayer=self.visibility),
                    XWORLD=NS(CanSeeTileToTile=lambda origin, dest, _: dest in self.sight,
                              IsTileOutOfRange=lambda tile: tile < 0),
                    TACTICALRULES=NS(GetGameRulesCache_Unit=self.move_cache),
                    MissionRecorder=NS(QueueRoutineOverwatchMarker=lambda k, d: self.records.append((k, d))),
                    HasAmbushStationaryHazard=lambda who: who.ObjectID in self.hazard,
                    CanUseAction=lambda s, a, i: i in self.allowed and i < len(a.AvailableTargets),
                    CanUseMove=lambda *args: self.route_ok)
        self.t.X2Effect_AidProtocol = lambda x: x
        self.t.X2Effect_AidProtocol.BASE_DEFENSE = 20
        vars(self.t).update(dict.fromkeys(FIELDS.split(), 0))
        self.t.self = self.t
        self.t.Driver = self.t.Caster = None
        self.t.CastPoints = UCArray()
        self.t.Exposure = self.t.SharedPulls = None
        self.t.bRouteCompared = False
        self.t.OtherBasis = self.t.Reaction = self.t.Reason = ""
        self.t.Routes, self.t.Contacts, self.t.PossibleReactions = UCArray(), UCArray(), UCArray()
        bind(self.t)
        combat.AidRecipientGate = compile_fragment("AidRecipientGate", "SourceUnit,TargetUnit",
            function_body(COMBAT.read_text(encoding="utf-8-sig"), "AidRecipientGate"), {})
        support = function_body(COMBAT.read_text(encoding="utf-8-sig"), "ScoreSupport")
        support = support.replace("Risk = DefensiveRisk(", "Risk,RangedThreats,NearbyMelee = DefensiveRisk(")
        support = support.replace("class'APX_MedicalApproach'.static.", "Medicine.")
        combat.ScoreSupport = compile_fragment("ScoreSupport", "SourceUnit,TargetUnit,AbilityName,VisibleEnemies,Exposure=None,AidReview=None,RecipientID=0",
            "RangedThreats=0; NearbyMelee=0;" + support, dict(Medicine=NS(HasLastKit=lambda s: getattr(s, "last_kit", False)), ScoreAidDefense=combat.ScoreAidDefense, AidRecipientGate=combat.AidRecipientGate,
            FMax=max, eStat_HP="hp", DefensiveRisk=lambda s, refs, *_: (self.t.RiskAt(s, s.TileLocation), len(refs), 0)))

    def visibility(self, player, targets, cursor):
        """Make the hostile visible before only specified committed events."""
        if player == 1 and cursor in self.before:
            targets.extend(self.visible)

    def move_cache(self, soldier, cache):
        """Return a known or unavailable native movement cache for the alternative ally."""
        cache.UnitObjectRef = soldier
        cache.LastUpdateHistoryIndex = self.h.GetCurrentHistoryIndex()
        cache.AvailableActions = UCArray(self.move_actions or [])
        return self.move_actions is not None

    @staticmethod
    def project(soldier, points):
        """Spend one ordinary AP on a copy, preserving the actual native state."""
        points[:] = soldier.ActionPoints[1:]
        return bool(soldier.ActionPoints)

    def offer_other(self):
        """Add a real available index to the same native action."""
        self.action.AvailableTargets.AddItem(NS(PrimaryTarget=ref(self.other.ObjectID)))

    def arm(self, status="none", result="success"):
        """Insert an enemy order between the local turn boundaries."""
        ctx = ability(50, 77, "Overwatch", status)
        ctx.ResultContext = NS(HitResult=result)
        self.h.frames[2].GetContext = lambda: ctx
        self.h.add(rule("begin"))
        self.t.DetonationCaptureFrame = self.h.frames[-1]
        self.aim.bReactionFire = True

    def choose(self, mover=None, score=32.8, remember=True):
        """Feed the route into the real timing gate and collect all controller outputs."""
        mover = mover or self.mover
        self.action.AvailableTargets[0].PrimaryTarget = ref(mover.ObjectID)
        if remember:
            self.t.RememberMove(mover, UCArray([mover.TileLocation, 30, mover.TileLocation+1]), 26, "route")
        return self.t.ApplyAidTiming(self.t, self.h.GetCurrentHistoryIndex(), self.visible, self.source,
                                     self.action, 0, score, UCArray(), "")

    def test_move_then_recheck(self):
        """A covered endpoint below the support gate saves the cast and the cooldown."""
        self.assertEqual((True, self.mover, 0, 26, [10, 30, 11], "route"), self.choose())
        self.assertEqual((42, 0, 4.2), (self.t.OriginRisk, self.t.TransitRisk, self.t.EndRisk))
        self.assertEqual("aid_timing", self.records[0][0])
        for token in ("source=11", "recipient=12", "order=1", "reaction=no_aimed_lane", "defense=30",
                      "ap_cost=1", "cooldown=2", "future_order=unverified"):
            self.assertIn(token, self.records[0][1])
        self.assertEqual(["standard", "standard"], self.source.ActionPoints)

    def test_only_a_chosen_move_exports_the_recipient_route(self):
        """With two recorded routes, keep all caller outputs untouched if Aid wins."""
        self.t.RememberMove(self.source, UCArray([0, 1]), 31, "specialist")
        self.t.RememberMove(self.mover, UCArray([10, 30, 11]), 26, "recipient")
        self.source.upgrade = True
        result = self.t.Compare(self.source, self.mover, self.aid, self.action, 0, 32.8,
                                self.h.GetCurrentHistoryIndex(), self.visible, UCArray([99]), 7, "prior")
        self.assertEqual((0, [99], 7, "prior"), result)
        self.source.upgrade = False
        self.assertEqual((True, self.mover, 0, 26, [10, 30, 11], "recipient"), self.choose(remember=False))

    def test_no_movement_points_beat_a_higher_original_score(self):
        """Redirect a currently legal cast to a stranded soldier, preserving its actual index."""
        self.offer_other()
        moved, actor, index, score, path, evidence = self.choose()
        self.assertEqual((False, self.source, 1, [], ""), (moved, actor, index, path, evidence))
        self.assertAlmostEqual(16 + 0.4*33.6, score)
        self.assertEqual("no_move_points", self.t.OtherBasis)
        self.assertIn("reason=other_remains_exposed order=2", self.records[0][1])

    def test_without_recipient_route_still_compare_stranded_alternative(self):
        """A missing proposal must not suppress a better legal native recipient."""
        self.offer_other()
        self.mover.ap = 0
        self.exposed[10] = 8
        moved, actor, index, score, path, evidence = self.choose(score=20.48, remember=False)
        self.assertEqual((False, self.source, 1, [], ""), (moved, actor, index, path, evidence))
        self.assertAlmostEqual(16 + 0.4*33.6, score)
        self.assertEqual("no_move_points", self.t.OtherBasis)

    def test_only_exposed_destinations(self):
        """An ally able to move but exposed across the entire cache also qualifies."""
        self.offer_other()
        self.other.ap = 1
        self.other.tiles = [21, 22, 23]
        self.exposed.update({22: 17, 23: 19})
        self.assertEqual(1, self.choose()[2])
        self.assertEqual("all_cached_exposed", self.t.OtherBasis)
        self.assertAlmostEqual(16 + 0.4*17*1.4, self.t.OtherValue)

    def test_full_cache_or_planned_escape(self):
        """One low-risk tile, including the last one or a recorded route, prevents direct retargeting."""
        for planned in (False, True):
            with self.subTest(planned=planned):
                self.setUp()
                self.offer_other()
                self.other.ap = 1
                self.other.tiles = [21, 22, 23]
                self.exposed[23] = 3
                if planned:
                    self.t.RememberMove(self.other, UCArray([20, 23]), 26, "other")
                self.assertTrue(self.choose()[0])
                self.assertEqual(-1, self.t.OtherIndex)

    def test_unknown_mobility_is_not_immobility(self):
        """Lack of a route, an empty cache or exhausted work allowance proves no exposure floor."""
        self.other.ap = 1
        self.t.Contacts.extend(self.visible)
        for tiles, pairs in (([], 20), ([21, 22], 1), (list(range(257)), 384)):
            self.other.tiles = tiles
            self.t.RemainingPairs = pairs
            self.assertEqual((-1, "mobility_unknown"), self.t.RemainingRisk(self.other, ""))
        self.other.GetVisualizer = lambda: None
        self.offer_other()
        self.assertTrue(self.choose()[0])
        self.assertEqual(0, self.t.OtherID)

    def test_rank_all_native_targets_even_when_order_changes(self):
        """A wounded stranded ally wins over a healthier candidate in either native order."""
        self.offer_other()
        wounded = self.objects[14] = soldier(14, 24, 0)
        wounded.hp = 4
        self.action.AvailableTargets.AddItem(NS(PrimaryTarget=ref(14)))
        self.t.Contacts.extend(self.visible)
        for index in (2, 1):
            self.t.FindOther(self.source, self.action, 0)
            self.assertEqual((14, index), (self.t.OtherID, self.t.OtherIndex))
            self.action.AvailableTargets[1:] = self.action.AvailableTargets[1:][::-1]
            self.t.OtherValue = self.t.OtherID = 0

    def test_observed_transit_fire_despite_safe_endpoint(self):
        """An observed arm and LOS at an intermediate step justify defending the traveler."""
        self.arm()
        self.sight = {30}
        self.offer_other()
        self.assertEqual((False, self.source, 0), self.choose()[:3])
        self.assertEqual("observed_arm", self.t.Reaction)
        self.assertAlmostEqual(30.8, self.t.TransitRisk)
        self.assertEqual("protect_transit", self.t.Reason)

    def test_visible_arm_without_movement_line(self):
        """LOS only at the origin is insufficient to claim incoming fire during the move."""
        self.arm()
        self.sight = {10}
        self.assertTrue(self.choose()[0])
        self.assertEqual("no_aimed_lane", self.t.Reaction)

    def test_no_private_reserve_inference(self):
        """Hidden, interrupted, failed or stale arms and later shots leave readiness uncertain."""
        for cause in ("hidden", "interrupt", "failed", "spent", "gap", "old", "limit"):
            with self.subTest(cause=cause):
                self.setUp()
                self.arm(status=cause, result="miss" if cause == "failed" else "success")
                if cause == "hidden":
                    self.before.clear()
                if cause == "spent":
                    self.h.add(ability(50, 78, "OverwatchShot"))
                    self.before.add(3)
                if cause == "gap":
                    self.h.frames[1] = None
                if cause == "old":
                    self.h.add(rule("end"))
                if cause == "limit":
                    for _ in range(256):
                        self.h.add(None)
                self.assertFalse(self.t.SawArm(1, self.h.GetCurrentHistoryIndex(), UCArray([50])))
        for field in ("NumReserveActionPoints", ".Ammo", "GetCurrentCooldown", "CanActivateAbility"):
            self.assertNotIn(field, SOURCE)

    def test_possible_fire_healthy_vs_wounded(self):
        """Unobserved readiness requires a large risk drop without a worse transit or low HP."""
        for health, transit, expected in ((8, 22, True), (4, 22, False), (8, 35, False)):
            self.setUp()
            self.aim.bReactionFire = True
            self.mover.hp = health
            self.exposed[30] = transit
            self.assertEqual(expected, self.choose()[0])
            self.assertEqual("unknown", self.t.Reaction)

    def test_bypass_and_mixed_capabilities(self):
        """DeadEye, indirect and guaranteed attacks add no defense value. A mixed enemy remains."""
        for key in ("bGuaranteedHit", "bIndirectFire", "bMultiTargetOnly"):
            setattr(self.aim, key, True)
            self.assertEqual(0, self.t.DefenseMode(self.enemy))
            setattr(self.aim, key, False)
        self.shot.AbilityToHitCalc = NS(Class="X2AbilityToHitCalc_DeadEye")
        self.t.ReadContacts(self.source, self.visible, self.t.Contacts, self.t.PossibleReactions)
        self.assertEqual([], self.t.Contacts)
        self.enemy.Abilities.AddItem(ref(52))
        self.assertEqual(-1, self.t.DefenseMode(self.enemy))
        self.objects[52] = NS(bRemoved=False, OwnerStateObject=ref(50),
                              GetMyTemplate=lambda: NS(AbilityToHitCalc=self.aim, bIsPassive=False,
                                                       Hostility="offensive"))
        self.assertEqual(1, self.t.DefenseMode(self.enemy))
        self.aim.bReactionFire = True
        self.assertEqual(2, self.t.DefenseMode(self.enemy))
        self.t.ReadContacts(self.source, self.visible, self.t.Contacts, self.t.PossibleReactions)
        self.assertEqual([50], self.t.PossibleReactions)
        code = function_body(COMBAT.read_text(encoding="utf-8-sig"), "ChooseAction")
        self.assertIn("BestSupportTarget(UnitState, Candidate, AbilityName, AidContacts, AidExposure, CandidateScore, AidReview)", code)
        selection = function_body(COMBAT.read_text(encoding="utf-8-sig"), "BestSupportTarget")
        self.assertIn("ScoreSupport(UnitState, TargetUnit, AbilityName, AidContacts, AidExposure, AidReview,", selection)

    def test_still_exposed_destination_and_close_scores(self):
        """Do not switch on a nominal improvement or an alternative only slightly better."""
        self.offer_other()
        self.exposed[11] = 29
        self.assertEqual((False, self.source, 0), self.choose()[:3])
        self.assertEqual("exposed_endpoint", self.t.Reason)
        self.t.EndRisk = 14
        self.assertEqual(0, self.t.SelectOrder(1, 26, self.t.OtherValue-1))

    def test_specialist_must_afford_both_orders(self):
        """Self-casts require another ordinary point and must preserve a retained attack."""
        self.exposed.update({0: 30, 1: 3})
        self.assertTrue(self.choose(self.source, score=32)[0])
        self.source.ActionPoints.pop()
        self.assertFalse(self.t.CanWait(self.source, self.source, self.aid))
        self.source.ActionPoints.append("special")
        self.assertFalse(self.t.CanWait(self.source, self.source, self.aid))
        self.source.ActionPoints[1] = "standard"
        self.t.APX_ActionEconomy.GetRetainedAttack = lambda *_:(True,77,50,44)
        self.assertFalse(self.choose(self.source, 60, False)[0])
        self.assertEqual("preserve_attack", self.t.Reason)

    def test_unsupported_effect_cost_or_upgrade(self):
        """Preserve an upgraded or unrecognized order instead of assuming free deferral."""
        self.source.upgrade = True
        self.assertFalse(self.choose()[0])
        self.assertEqual(("additional_covering_fire", 3), (self.t.Reason, self.t.CooldownTurns))
        self.source.upgrade = False
        self.effect.WatchRule = "other"
        self.assertFalse(self.t.CanWait(self.source, self.mover, self.aid))
        self.effect.WatchRule = "begin"
        self.template.AbilityCosts.AddItem(2)
        self.assertFalse(self.t.CanWait(self.source, self.mover, self.aid))

    def test_no_route_or_invalid_blue(self):
        """Reject wrong origins, non-constructive scores, long paths, revisits and dashes."""
        for path, score in (([5, 11], 27), ([10, 11], 2), ([10, 10], 26), (list(range(10, 50)), 26)):
            self.t.RememberMove(self.mover, UCArray(path), score, "")
        self.assertEqual([], self.t.Routes)
        self.assertFalse(self.choose(remember=False)[0])
        self.assertEqual([], self.records)
        self.mover.cache.GetPathCostToTile = lambda _: 14
        self.assertFalse(self.choose()[0])
        self.assertEqual("unsupported_order", self.t.Reason)
        self.mover.cache.GetCacheOriginAndMaxCost = lambda: (40, 24)
        self.assertFalse(self.t.IsBlue(self.mover, UCArray([10, 11])))

    def test_preserve_native_guards(self):
        """Recheck the new target, owner, hazards, ruler and current history before replacement."""
        self.offer_other()
        self.allowed.remove(1)
        self.assertEqual((False, self.source, 0), self.choose()[:3])
        self.assertEqual("recheck_failed", self.t.Reason)
        self.allowed.add(1)
        self.ruler = True
        self.assertFalse(self.choose(remember=False)[0])
        self.ruler = False
        self.hazard.add(12)
        self.assertFalse(self.choose(remember=False)[0])
        self.hazard.clear()
        self.t.CanUseMove = lambda *_: False
        self.action.AvailableTargets.Length = 1
        self.assertFalse(self.choose(remember=False)[0])
        self.assertEqual("recheck_failed", self.t.Reason)

    def test_epoch_without_detonation_and_after_off(self):
        """Match exact history/frame with no pending area attack. Reject OFF, rewind or a replacement."""
        self.assertTrue(self.t.IsCurrentAidDecision(2))
        self.t.bEnabled = False
        self.assertFalse(self.t.IsCurrentAidDecision(2))
        self.t.bEnabled = True
        self.assertFalse(self.t.IsCurrentAidDecision(1))
        self.h.frames[2] = NS()
        self.assertFalse(self.choose()[0])
        self.assertEqual([], self.records)

    def test_explicit_movement_block(self):
        """Only explicit native failure counts when a soldier still has AP."""
        self.offer_other()
        self.other.ap = 1
        self.exposed[21] = 3
        entry = NS(AbilityObjectRef=ref(105), bInputTriggered=True, AvailableCode="AA_Success")
        for actions in (None, [], [entry]):
            self.move_actions = actions
            self.assertFalse(self.t.MoveRejected(self.other))
        entry.AvailableCode = "AA_UnitIsImmobilized"
        self.assertTrue(self.t.MoveRejected(self.other))
        self.assertEqual(1, self.choose()[2])
        self.assertEqual("standard_move_blocked", self.t.OtherBasis)

    def test_decision_fragments_end_to_end(self):
        """Run MakeDecision's real initialization, losing route and squad gate through revalidation."""
        start = DECISION.index("if (bVisibleThreats && DelayedThreatEnemies.Length")
        init = DECISION[start:DECISION.index("if (bVisibleThreats && UseExplosiveGrenades", start)]
        init = init.replace("new(self) class'APX_AidTiming'", "Timing")
        start = DECISION.index("if (AidTiming != none && bCandidateMove")
        remember = DECISION[start:DECISION.index("if (UnitOverwatchPosition.UnitID > 0", start)]
        start = DECISION.index("if (AidTiming != none && bHavePlan")
        finish = DECISION[start:DECISION.index("if (bHavePlan && !bMove && BestUnit != none && BestUnit.IsConcealed())", start)]
        # Expose out arguments only if the real short-circuit guards reached the call.
        finish = finish.replace("&& ApplyAidTiming(", ") { Replace," + OUTPUTS + " = ApplyAidTiming(")
        finish = finish.replace("BestMissionContactEvidence))", "BestMissionContactEvidence); if (Replace)")
        finish = finish.replace("if (AidTiming != none && !IsCurrentAidDecision", "} if (AidTiming != none && !IsCurrentAidDecision")
        body = ('AidTiming=none; BestUnit=Source; BestAction=Offer; BestTargetIndex=0; BestScore=32.8; BestPath=UCArray();'
                'BestMissionContactEvidence=""; bMove=false; BestMovePlanner="";'
                + init + remember + finish + 'return (bMove,BestMovePlanner,' + OUTPUTS + ');')
        for blocked in ("", "bPenalizedMissionMove", "bSquadUrgentHealAvailable",
                        "bAnyReadyObjective", "bPatrolActive", "iCandidateEmergencyRoute"):
            with self.subTest(blocked=blocked):
                self.setUp()
                args = dict(vars(self.t), Timing=self.t, AreaExits=None, Source=self.source, UnitState=self.mover,
                            FocusHistoryIndex=2, DelayedThreatEnemies=self.visible, bVisibleThreats=True, bRangedFocusGoal=True, RangedTargetID=50,
                            bSquadUrgentHealAvailable=False, CivilianMargin=-1,
                            bCandidateMove=True, MissionMovePlanner="mission", iCandidateRoutine=0,
                            iCandidateEmergencyRoute=0, bPenalizedMissionMove=False, bPatrolActive=False,
                            CandidatePath=UCArray([10, 30, 11]), Score=26, CandidateContactEvidence="route",
                            bHavePlan=True, bArea=False, bAnyReadyObjective=False, Offer=self.action,
                            PatrolAmbushPlanner=NS(HasActiveStaging=lambda: False), BestLocations=UCArray())
                if blocked:
                    args[blocked] = True
                choice = compile_fragment("AidDecision", "", body, args)()
                if blocked:
                    self.assertEqual((False, "", self.source, 0, 32.8, [], ""), choice)
                else:
                    self.assertEqual((True, "mission", self.mover, 0, 26, [10, 30, 11], "route"), choice)

    def test_budget_is_independent_of_native_target_order(self):
        """One large envelope fits. Inspect the highest potential benefit first, even on a tie."""
        self.t.Contacts.extend(self.visible)
        for number, hp in ((13, 7), (14, 4), (15, 8), (16, 4)):
            who = self.objects[number] = soldier(number, 100*number, int(number != 15))
            who.hp = hp
            who.tiles = list(range(2000, 2200))
        for order in permutations((13, 14, 15, 16)):
            self.action.AvailableTargets = UCArray(NS(PrimaryTarget=ref(i)) for i in (12,) + order)
            indices = UCArray()
            self.t.OrderAlternatives(self.source, self.action, 0, indices)
            self.assertEqual([14, 16, 13, 15], [order[i-1] for i in indices])
            self.t.OtherValue = self.t.OtherID = self.t.UnknownMobility = 0
            self.t.FindOther(self.source, self.action, 0)
            self.assertEqual((14, order.index(14)+1), (self.t.OtherID, self.t.OtherIndex))
            self.assertEqual((184, 2), (self.t.RemainingPairs, self.t.UnknownMobility))
