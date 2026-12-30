"""#518. Run the final squad shot/route comparison and both controller dispatches."""
from math import ceil
import os
import re
from types import FunctionType, SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

import test_cone_terrain as terrain
import test_contact_choice_v139 as orders
import test_detonation_escape as det
import test_last_soldier as last
import test_routine_contact_budget_v55 as contact
import test_standard_shot_v143 as direct
from test_live_unit_stats import UCArray
from test_routine_contact_budget_v55 import compile_fragment
from test_ui_gating import CLASSES, CHECKS, function_body

SOURCE = CHECKS.without_comments((CLASSES / "APX_ConeRetreat.uc").read_text())
FIELDS = ",".join(re.findall(r"^var private(?:write)? \S+ (.*?);", SOURCE, re.M)).replace(" ", "")
tile, ref = terrain.tile, terrain.ref


def compile_comparison():
    """Translate actual UC out parameters, defaults and object creation. Share each method once."""
    methods = {}
    for name, args in re.findall(r"\bfunction\s+\w+\s+(\w+)\(([^)]*)\)", SOURCE, re.S):
        params = ",".join(arg.split()[-1] for arg in args.split(",") if arg.strip())
        body = function_body(SOURCE, name)
        body = body.replace("while (ExitProbes < 2 && Cover > 0 && Driver.IsCurrentAidDecision(DecisionIndex))",
                            "for attempt in range(2 - ExitProbes)")
        body = body.replace("++ExitProbes;", "if (Cover.value <= 0 || !Driver.IsCurrentAidDecision(DecisionIndex)) return false; ++ExitProbes;")
        body = re.sub(r"new class'APX_(\w+)'", r"New\1()", body)
        body = re.sub(r"class'(\w+)'\.static\.", r"\1.", body)
        body = body.replace("local GameRulesCache_Unit Cache;", "Cache=NS();")
        body = body.replace("local int Released, Linked;", "Released=0; Linked=0;")
        body = body.replace("local array<TTile> Allies;", "Allies=UCArray();")
        body = body.replace("local float ExtraRisk;", "ExtraRisk=0;")
        body = body.replace("local array<float> Reaches, Weights;", "Reaches=UCArray(); Weights=UCArray();")
        body = body.replace("local array<StateObjectReference> Others, EmptyObjects;",
                            "Others=UCArray(); EmptyObjects=UCArray();")
        body = body.replace("APX_CombatPlanner.GetKnownSourceBenefits(",
                            "Released,Linked=APX_CombatPlanner.GetKnownSourceBenefits(")
        body = body.replace("Chance = WeaponAction.GetShotBreakdown(ShotTarget, Breakdown);",
                            "Chance,Breakdown=WeaponAction.GetShotBreakdown(ShotTarget);")
        body = body.replace("WeaponAction.GetDamagePreview(ShotTarget.PrimaryTarget, Low, High, AllowsShield);",
                            "Low,High,AllowsShield=WeaponAction.GetDamagePreview(ShotTarget.PrimaryTarget);")
        body = re.sub(r"if \(Routes == none \|\| !(Routes.ReadRetainedMove\(.*?\))\)",
                      r"if (Routes != none) ok,Path,MoveScore=\1; if (Routes == none || !ok)", body)
        body = re.sub(r"if \(!(Driver.VerifyRetainedDetonationPath\(.*?\))\)",
                      r"ok,MoveAP,MoveCost,ExtraRisk,Reason,Detail=\1; if (!ok)", body, flags=re.S)
        body = body.replace("Status = APX_ContactEnvelope.AssessRoute(", "Status,Detail=APX_ContactEnvelope.AssessRoute(")
        body = body.replace('FirstVeto = Reason $ "." $ Detail;', 'FirstVeto = Reason + "." + Detail;')
        body = re.sub(r"\b(Result|Destination)\b", "MoveDiagnostic", body)
        methods[name] = compile_fragment(name, params, "global " + FIELDS + ";" + body, {}).__code__
    return methods


def controller():
    """Join MakeDecision's winner selection and pre-receipt gate to the real native calls."""
    main = orders.MAIN
    start = main.index("if (!bMove && !bArea && !bPairedFire")
    gate = main.index("bCheckAid =", start)
    body = main[start:orders.mobility_start()]
    body = body.replace("new(self) class'APX_ConeRetreat'", "NewReview()")
    body = body.replace("class'APX_LastSoldier'.static.", "Last.")
    move = main.index("MoveAPBefore = BestUnit.NumActionPoints();", gate)
    end = main.index(";", main.index("bSuccess = PC.GameStateMoveUnitSingle", move))
    shot = main.index("if (bCheckApproach && (!Approach.CurrentMap()", end)
    call = main.index("SubmittedContext = class'XComGameStateContext_Ability'", shot)
    body += "if (bMove) {" + main[move:end+1] + "} else {" + main[shot:main.index("if (FireOrder != none", shot)]
    body += main[call:main.index(";",call)+1].replace("class'XComGameStateContext_Ability'.static.", "Native.") + "}"
    fields = ("BestUnit,BestAction,BestTargetIndex,bMove,BestPath,BestMovePlanner,BestScore,BestMissionContactEvidence,bSelectedRoute,"
              "bSelectedFirstBlue,RejectedContactFrame,ConeReview")
    return compile_fragment("dispatch", "", "global " + fields + ";" + body, {}).__code__


def bind_priorities(c, mission, members):
    """Reuse the actual lone-survivor, target slot and mission priority gates."""
    env = dict(XCOMHISTORY=c.history, APX_SquadPlanner=NS(IsLocalSoldier=c.local), Members=members,
               APX_MissionPlanner=mission, INDEX_NONE=-1, XComGameState_Ability=lambda v:v,
               eHostility_Offensive="offensive")
    obj = NS()
    for name, params in (("IsAlone", "Soldier"), ("PriorityReason", "Soldier,bUrgent"),
                         ("IsShotCandidate", "Soldier,Action,TargetIndex,VisibleEnemies")):
        body = last.adapt(function_body(last.SOURCE, name))
        setattr(obj, name, compile_fragment(name, params, "bFound=false;" + body, env))
    return obj


def retained(path):
    """Read the exact per-owner route from AidTiming, including the absent-owner case."""
    source = (CLASSES / "APX_AidTiming.uc").read_text()
    routes = UCArray([NS(UnitID=63480, Path=path, Score=34.11)])
    body = function_body(source, "ReadRetainedMove").replace("= Routes[Index].Path;", "= UCArray(Routes[Index].Path);")
    body = re.sub(r"return (\w+);", r"return \1,Path,Score;", body)
    read = compile_fragment("ReadRetainedMove", "UnitID,Path,Score", body, dict(Routes=routes, INDEX_NONE=-1))
    return NS(Routes=routes, ReadRetainedMove=read, MatchesOrder=lambda *_:False)


class RetreatTests(unittest.TestCase):
    """One shared frame, equipped shooter, visible foes, action cache and exact route."""

    @classmethod
    def setUpClass(cls):
        """Compile existing readers once without inheriting their individual cases."""
        terrain.TerrainTests.setUpClass()
        direct.StandardShotTests.setUpClass()
        cls.methods = compile_comparison()
        cls.dispatch = controller()
        cls.envelope = contact.RoutineContactBudgetTests()
        cls.envelope.setUp()
        paths = det.DetonationDecisionTests()
        paths.setUp()
        cls.path_env = paths.env

    def setUp(self):
        """Use D15 with a synthetic open route. Native path availability in S9 is unknown."""
        self.f = f = terrain.TerrainTests()
        f.setUp()
        self.c = c = f.c
        self.d = d = direct.StandardShotTests()
        d.setUp()
        self.addCleanup(d.doCleanups)
        self.members = [c.victim, c.objects[63474], c.objects[63468], c.objects[63486]]
        self.equip()
        self.path = UCArray(tile(26,y,5) for y in range(13,28))
        self.routes = retained(self.path)
        self.budget = NS(value=48)
        self.plan = NS(HasActiveMissionDeadline=lambda:False, ShouldEvacuate=lambda _:False,
                       HasBleedingSquadmate=lambda _:False)
        self.last = bind_priorities(c, self.plan, self.members)
        self.bind_frame()
        self.setup_path()
        self.review = self.bind()
        self.move, self.cast, self.marker = Mock(), Mock(), Mock()

    def bind_frame(self):
        """Bind the real controller history gates to one committed decision."""
        c = self.c
        frame = dict(bEnabled=True, DetonationCaptureHistory=c.history, XCOMHISTORY=c.history,
                     DetonationCaptureFrame=c.frame, TACTICALRULES=c.rules, WorldInfo=NS(Pauser=None))
        frame["IsCurrentAidDecision"] = compile_fragment("IsCurrentAidDecision", "HistoryIndex",
            function_body(last.CONTROLLER,"IsCurrentAidDecision"), frame)
        self.current = compile_fragment("CurrentFireDecision", "HistoryIndex,PlayerID",
            function_body(last.CONTROLLER,"CurrentFireDecision"), frame)
        self.driver = NS(CanUseMove=Mock(return_value=True), CanUseAction=Mock(return_value=True),
                         VerifyRetainedDetonationPath=self.verify, IsCurrentAidDecision=frame["IsCurrentAidDecision"])

    def equip(self):
        """Join the #512 weapon fixture to the #514 history under the actual sniper and enemy IDs."""
        c, d = self.c, self.d
        for key in ("Abilities","ActionPoints","InventoryItems","IsAbleToAct","HasSoldierAbility",
                    "IsUnitAffectedByEffectName"):
            setattr(c.victim, key, getattr(d.unit, key))
        vars(c.victim).update(GetReference=lambda:ref(63480), UnitSize=1, ReserveActionPoints=UCArray(),
                              FindAbility=lambda _:ref(222), NumActionPoints=lambda:len(c.victim.ActionPoints),
                              NumActionPointsForMoving=lambda:len(c.victim.ActionPoints))
        c.stats["eStat_ArmorPiercing"] = 0
        c.victim.GetCurrentStat = lambda name:c.stats["hp" if name == "eStat_HP" else name]
        d.ability.OwnerStateObject = d.item.OwnerStateObject = d.cache.UnitObjectRef = ref(63480)
        d.ability.GetMyTemplateName = lambda:"SniperStandardFire"
        template = d.ability.GetMyTemplate()
        template.AbilityTargetEffects.pop()
        template.AbilityCosts[0].GetPointCost = lambda *_:2
        template.Hostility = "offensive"
        d.item.GetMyTemplate().BaseDamage.Damage = 5
        d.ability.GetDamagePreview.return_value = direct.offers.bounds(4,6)
        d.ability.tables[63507] = direct.regen.shot_table(61)
        d.link.PrimaryTarget = ref(63507)
        d.action.AvailableTargets[:] = [d.link]
        d.s.caches[63480] = d.cache
        d.cache.AvailableActions.append(NS(AbilityObjectRef=ref(222), AvailableCode="AA_Success", bInputTriggered=True))
        d.s.player.ObjectID = 77
        c.objects.update({11:d.ability, 31:d.item, 77:d.s.player,
                          222:NS(ObjectID=222, OwnerStateObject=ref(63480), bRemoved=False)})
        world = d.scene.world
        vars(world.history).update(vars(c.history))
        world.history.Units = self.members
        c.rules.GetGameRulesCache_Unit = world.rules.GetGameRulesCache_Unit
        vars(world.rules).update(vars(c.rules))
        for enemy in (c.a,c.b):
            enemy.stats = {"mobility":14,"pierce":0,"eStat_HP":10,"eStat_ShieldHP":0}
            vars(enemy).update(GetCurrentStat=enemy.stats.__getitem__, GetTeam=lambda:"Alien", GetMaxStat=lambda _:10,
                               IsMindControlled=lambda:False, GetRupturedValue=lambda:0, FindAbility=lambda _:ref(0),
                               IsImmuneToDamage=lambda _:False, GetArmorMitigationForUnitFlag=lambda:0)
        self.f.world.NumRebuilds = 0

    def setup_path(self):
        """Use the detonation recheck, including cache identity, cumulative cost and AP limits."""
        cache = self.cache = NS(UpdateTileCacheIfNeeded=Mock(), IsTileReachable=lambda _:True,
            GetCacheOriginAndMaxCost=lambda:(self.c.victim.TileLocation,20),
            BuildPathToTile=Mock(side_effect=lambda _:(True, UCArray(self.path))),
            GetPathCostToTile=lambda p:self.path.index(p))
        self.pawn = NS(m_kReachableTilesCache=cache, GetMobility=lambda:10)
        self.c.victim.GetVisualizer = lambda:self.pawn
        self.f.world.AreOtherUnitsOnTile = Mock(return_value=False)
        self.f.world.IsTileBlockedByUnitFlag = Mock(return_value=False)
        mission = NS(**vars(self.path_env["Mission"]))
        timed = mission.CheckTimedObjectPath
        self.hazard = Mock(return_value=False)
        hazards = dict(timed.__globals__, Hazard=NS(HasBlockingHazard=self.hazard))
        self.safety = Mock(wraps=FunctionType(timed.__code__, hazards))
        mission.CheckTimedObjectPath = self.safety
        verify = self.path_env["VerifyRetainedDetonationPath"]
        self.recheck = FunctionType(verify.__code__, dict(verify.__globals__, Mission=mission), argdefs=verify.__defaults__)

    def verify(self, actor, path, hidden, cover, *outputs):
        """Share the scalar budget with the terrain checks before and after the rebuilt route."""
        ok, _, cover.value, ap, cost, risk, reason, detail, _ = self.recheck(actor,path,hidden,cover.value,True)
        return ok, ap, cost, risk, reason, detail

    def ground(self):
        """Forward a single inspection to the actual #516 reader, preserving its shared budget."""
        obj = self.f.reader()
        evaluate = obj.Evaluate

        def inspect(actor, pos, scan, snapshot, cover):
            """Pass RemainingCover by reference."""
            ok, cover.value = evaluate(actor,pos,scan,snapshot,cover.value)
            return ok
        obj.Evaluate = inspect
        return obj

    def bind(self):
        """Connect the real UC methods to their current native observations."""
        c, d = self.c, self.d
        r = NS(**dict.fromkeys(FIELDS.split(","), 0))
        env = vars(r)
        env.update(Soldier=None, Here=None, Away=None, HereTerrain=None, AwayTerrain=None, Path=UCArray(),
                   ShotName="", Reason="", Detail="", Priorities="", INDEX_NONE=-1, NS=NS, UCArray=UCArray, string=str,
                   XCOMHISTORY=c.history, XWORLD=self.f.world, TACTICALRULES=c.rules, XComGameState_Unit=lambda v:v,
                   XComGameState_Ability=lambda v:v, eStat_HP="eStat_HP", FCeil=ceil,
                   Repl=str.replace, APX_ExplosiveCoverKnowledge=self.f.cover, APX_LastSoldier=self.last,
                   APX_AidTiming=NS(MoveRejected=Mock(return_value=False), SawArm=Mock(return_value=False)),
                   APX_MissionPlanner=self.plan, APX_ActionEconomy=NS(HasVisibleRulerReaction=Mock(return_value=False)),
                   APX_ContactEnvelope=NS(AssessRoute=Mock(side_effect=self.contacts)),
                   APX_CombatPlanner=NS(IsVisibleHostile=c.hostile, ReadBindReleaseThreshold=Mock(return_value=0),
                                       GetKnownSourceBenefits=Mock(return_value=(0,0))),
                   NewConeReplies=c.reader, NewConeTerrain=self.ground, NewShotOffers=lambda:d.store,
                   APX_ChainRisk=NS(Threatened=lambda *_:False), APX_ShotOffers=d.live)
        for name, code in self.methods.items():
            env[name] = FunctionType(code, env, argdefs=(0,) if name == "ReadShot" else None)
        env["self"] = r
        env["NewConeRetreat"] = self.bind
        return r

    def contacts(self, actor, path, *args):
        """Project the path onto the detector fixture's straight lane and run the actual LOS budget."""
        origin = path[0].Y
        route = UCArray(100*(step.Y-origin) for step in path)
        observer = self.envelope.fixture.soldier(actor.ObjectID, actor.IsConcealed())
        status, _, _, _, detail = self.envelope.assess(observer,route,*args)
        return status, detail

    def choose(self, **overrides):
        """Start with the selected shot and execute the real comparison, validation and order branches."""
        c, d = self.c, self.d
        approach = orders.comparison(self.f.world, XCOMHISTORY=c.history, TACTICALRULES=c.rules,
                                     Squad=NS(IsLocalSoldier=c.local))
        row = NS(self=self.driver, NewReview=lambda:self.review, Last=self.last, LastSoldier=None, ConeReview=None, ConeTeam=None,
                 bEnabled=True, RepeatRisk=None, PullView=None, bMove=False, bArea=False, bPairedFire=False, bVisibleThreats=True,
                 bAnyReadyObjective=False, bSquadUrgentHealAvailable=False, CivilianMargin=-1, CivilianDelay=None, bPatrolActive=False,
                 PatrolAmbushPlanner=NS(HasActiveStaging=lambda:False), bFocusedGoal=False, bNativeStrikeOnly=False,
                 bRangedFocusGoal=False, DetonationDecisionHistory=-1, INDEX_NONE=-1, bContactSnapshotComplete=True,
                 ContactSnapshotUnits=c.f.visible, DelayedThreatEnemies=c.f.visible, AidTiming=self.routes, PairOpening=None, ContactOpening=None, ComparedRepeatArmID=0, SweepRecoveryUnit=None, bSweepReserve=False,
                 RemainingConcealmentChecks=12, RemainingTempoCoverChecks=self.budget, RemainingRoutineContactChecks=15,
                 RemainingContactTiles=128, RemainingContactLOS=256, ExplosionSnapshot=self.f.snapshot,
                 Approach=approach, BestMovePlanner="", BestPath=UCArray(), BestLocations=UCArray(), BestScore=45.84,
                 BestUnit=c.victim, BestAction=d.action, BestTargetIndex=0, Ability=d.ability, bSelectedRoute=False,
                 bCoordinateOpening=False, bContactReactionSelected=False, AmbushOutcome="", PlayerRef=ref(77),
                 FocusHistoryIndex=7, DetonationCaptureFrame=c.frame, RejectedContactFrame=None, DecisionInterval=0.1,
                 FMax=max, CurrentFireDecision=self.current,
                 MissionRecorder=NS(QueueRoutineOverwatchMarker=self.marker), XGUnit=lambda v:v,
                 OrderGuard=None, PermitSubmission=lambda *_:True,
                 PC=NS(m_kPathingPawn=NS(ClearAllWaypoints=lambda:None),GameStateMoveUnitSingle=self.move), Native=NS(ActivateAbility_ReturnContext=self.cast))
        vars(row).update(overrides)
        FunctionType(self.dispatch, vars(row))()
        return row

    def test_concurrent_priorities(self):
        """Only ranged focus can never veto a comparison, across every combination of blockers."""
        for mask in range(512):
            bits = [bool(mask & (1 << k)) for k in range(9)]
            self.assertEqual(bool(mask & ~128), self.review.CapturePriorities(*bits), mask)
            self.assertIn("ranged_focus=" + str(bits[7]), self.review.Priorities)

    def test_focus_and_rescue(self):
        """A simultaneous rescue still keeps the original single order and reports both causes."""
        self.keep("controller", bRangedFocusGoal=True, bSquadUrgentHealAvailable=True)
        line = self.marker.call_args.args[1]
        self.assertIn("ranged_focus=True", line)
        self.assertIn("heal=True", line)
        self.d.ability.GetShotBreakdown.assert_not_called()

    def test_single_critical_escape(self):
        """One lethal claw, blocked first route, failed rebuild and verified blue exit."""
        self.c.f.visible[:] = [ref(63507)]
        self.c.objects[63507].strike.GetMyTemplate().AbilityToHitCalc.bAllowCrit = True
        self.c.stats["hp"] = 5
        self.pawn.GetMobility = lambda:16
        self.driver.CanUseMove.side_effect = [False, True, True]
        retried = NS(Begin=Mock(return_value=True), BuildNext=Mock(side_effect=[False, True]))
        self.review.NewConeEscape = lambda:retried
        self.choose()
        self.assertEqual("retreat", self.review.Reason, self.marker.call_args)
        self.assertEqual((2, 1), (self.review.ExitProbes, self.review.MoveAP))
        self.assertIn("route_blocked", self.review.FirstVeto)
        self.move.assert_called_once()
        self.cast.assert_not_called()

    def test_controller_replaces_shot(self):
        """A reachable open lane outside both ranges beats the higher shot score. No second order."""
        row = self.choose()
        self.assertEqual("retreat", self.review.Reason, self.marker.call_args)
        self.assertEqual(("cone_retreat",34.11), (row.BestMovePlanner,row.BestScore))
        self.move.assert_called_once_with(self.pawn, self.path)
        self.cast.assert_not_called()
        self.assertEqual(32, self.budget.value)
        self.cache.BuildPathToTile.assert_called_once()
        self.d.ability.GetShotBreakdown.assert_called_once()
        self.d.ability.GetDamagePreview.assert_called_once()
        marker, line = self.marker.call_args.args
        self.assertEqual("cone_retreat", marker)
        for field in ("shot=SniperStandardFire item=31 target=63507", "origin=26/13/5 destination=26/27/5",
                      "shot_ap=2 move_ap=2 cost=14", "kill=0", "on_survival=5-5/63506.1/63507.1",
                      "on_kill=3/4", "after_move=0-0/63506.0/63507.0", "terrain_here=1/40/1/1/1/0/0/15/15"):
            self.assertIn(field, line)

    def keep(self, reason, **flags):
        """Check that the original target slot survives a veto through actual ability submission."""
        self.choose(**flags)
        self.assertEqual(reason, self.review.Reason, self.marker.call_args)
        self.cast.assert_called_once_with(self.d.action,0,[])
        self.move.assert_not_called()

    def test_roof_alternative(self):
        """D15 on an open roof retains both threats, even with no fragile floor penalty."""
        self.path[:] = [self.path[0]] + [tile(x,14,5) for x in range(27,32)]
        self.f.world.TileHasFloorThatIsDestructible.return_value = False
        self.f.world.TileHasFloorThatIsDestructible.side_effect = None
        self.keep("reply_remains", bRangedFocusGoal=True)
        self.assertEqual(2, self.review.Away.Approaching)
        self.assertIn("after_move=5-5/63506.2/63507.2", self.marker.call_args.args[1])

    def test_descend_outside_both(self):
        """An otherwise verified descent works when even the horizontal lower bound excludes both."""
        self.path[-1].Z = 1
        self.choose(MissionRecorder=None, bRangedFocusGoal=True)
        self.assertEqual((2,0), (self.review.Away.Outside, self.review.AwayTerrain.FloorKind))
        self.move.assert_called_once_with(self.pawn,self.path)
        self.marker.assert_not_called()

    def test_descend_unresolved(self):
        """One short descent cannot convert unknown cross-level geometry into safety."""
        del self.path[4:]
        self.path[-1].Z = 1
        self.keep("unknown_exit")
        self.assertIn("after_move=unknown",self.marker.call_args.args[1])

    def test_marginal_kill_requires_spare_ap(self):
        """A low-chance kill yields only to a fully checked one-AP escape."""
        self.c.b.stats["eStat_HP"] = 4
        self.d.ability.tables[63507] = direct.regen.shot_table(12)
        self.pawn.GetMobility = lambda:16
        self.choose()
        self.assertAlmostEqual(.12,self.review.ShotKill)
        self.assertEqual(("retreat",1),(self.review.Reason,self.review.MoveAP))
        self.move.assert_called_once()
        self.cast.assert_not_called()

    def test_safe_shot(self):
        """Killing just 63507 can lift the lethal threshold. Keep a possible finish even at 61%."""
        self.c.b.stats["eStat_HP"] = 4
        self.keep("shot_may_save")
        self.assertAlmostEqual(0.61, self.review.ShotKill)
        self.assertEqual((3,4), (self.review.SurvivingLow,self.review.SurvivingHigh))
        self.cache.BuildPathToTile.assert_not_called()

    def test_regeneration_and_lethal_miss(self):
        """The installed stock can finish a regenerating enemy on a miss. Do not apply a future heal."""
        c = self.c
        active, tick = self.d.scene.install_regeneration(2)
        active.ApplyEffectParameters.TargetStateObjectRef = ref(63507)
        c.objects[55] = active
        c.b.AffectedByEffects.append(ref(55))
        c.b.stats["eStat_HP"] = 2
        self.d.install_stock(2)
        self.keep("shot_may_save")
        self.assertAlmostEqual(1, self.review.ShotKill)
        self.assertEqual(39, self.review.MissKill)
        tick.assert_not_called()

    def test_d18_and_other_floor(self):
        """D18-like 7 HP and mixed heights do not justify an override or an extra weapon preview."""
        self.c.stats["hp"] = 7
        self.c.victim.TileLocation = tile(30,8,1)
        self.c.b.TileLocation.X, self.c.b.TileLocation.Z = 27,1
        self.d.ability.GetMyTemplateName = lambda:"StandardShot"
        self.keep("unknown_origin")
        self.assertEqual(1, self.review.Here.Missing)
        self.d.ability.GetShotBreakdown.assert_not_called()

    def test_followup_uses_new_health(self):
        """D16–17 control. After damage and a tick, price only the current target's observed HP."""
        self.d.ability.tables[63507] = direct.regen.shot_table(74)
        for health, expected in ((10,"retreat"),(7,"retreat"),(9,"retreat"),(6,"shot_may_save")):
            with self.subTest(hp=health):
                self.c.b.stats["eStat_HP"] = health
                result = self.compare_fresh()
                self.assertEqual(expected,result.Reason)
                self.assertEqual(health==6,result.ShotKill>0)

    def test_d6_other_group(self):
        """D6's lower group remains unknown. Do not borrow the D15 attack source IDs."""
        c = self.c
        c.f.visible.clear()
        for enemy in (c.foe(63501,24,28,1),c.foe(63502,26,24,1)):
            self.f.configure(enemy)
        self.d.link.PrimaryTarget = ref(63501)
        self.keep("unknown_origin")
        self.assertEqual((2,63501), (self.review.Here.Missing,self.review.TargetID))
        self.d.ability.GetShotBreakdown.assert_not_called()

    def test_ordinary_threshold(self):
        """D18 at 7 HP needs an additional environmental hazard to override the winning shot."""
        self.c.stats["hp"] = 7
        self.f.world.TileHasFloorThatIsDestructible.side_effect = None
        self.f.world.TileHasFloorThatIsDestructible.return_value = False
        self.keep("possible_only")
        self.assertEqual(1, self.review.Here.Threat())
        self.cache.BuildPathToTile.assert_not_called()

    def test_fragile_partial_threshold(self):
        """Two sources, 7 HP and exposed support warrant a verified exit when the shot cannot kill."""
        self.c.stats["hp"] = 7
        self.choose(bRangedFocusGoal=True)
        self.assertEqual((6,7), (self.review.Here.LossLow,self.review.Here.LossHigh))
        self.assertTrue(self.review.HereTerrain.bExposedFloor)
        self.move.assert_called_once_with(self.pawn, self.path)
        self.cast.assert_not_called()

    def test_partner_already_won(self):
        """No route belonging to the endangered sniper may displace a different winning soldier."""
        ally = self.members[1]
        action = NS(AbilityObjectRef=ref(333), AvailableTargets=self.d.action.AvailableTargets,
                    AvailableCode="AA_Success", bFreeAim=False, bInputTriggered=True)
        ability = NS(ObjectID=333, OwnerStateObject=ref(ally.ObjectID), bRemoved=False,
                     GetMyTemplate=self.d.ability.GetMyTemplate, GetMyTemplateName=lambda:"StandardShot",
                     SourceWeapon=ref(334))
        self.c.objects[333] = ability
        ally.ReserveActionPoints = UCArray()
        ally.GetCurrentStat = lambda name:7 if name in ("hp","eStat_HP") else 0
        ally.IsAbleToAct = lambda:True
        ally.TileLocation = tile(20,14,1)
        self.choose(BestUnit=ally, BestAction=action, Ability=ability, BestScore=55.0)
        self.cast.assert_called_once_with(action,0,[])
        self.move.assert_not_called()
        self.cache.BuildPathToTile.assert_not_called()
        self.assertIn("unit=63474",self.marker.call_args.args[1])

    def test_no_move_offer(self):
        """A teammate's proposal must never replace a missing offer for the selected soldier."""
        self.routes.Routes[0].UnitID = 63474
        self.keep("no_offer")
        self.cache.BuildPathToTile.assert_not_called()
        self.review.APX_AidTiming.MoveRejected.return_value = True
        self.assertFalse(self.review.ReadMove(self.routes))
        self.assertEqual("move_unavailable",self.review.Reason)

    def test_exact_native_path(self):
        """A new route to the same endpoint invalidates the entire stored proposal."""
        self.cache.BuildPathToTile.side_effect = lambda _:(True, UCArray(self.path[::2]))
        self.keep("retained_exit_native_path_rejected")
        self.assertEqual("path_changed",self.review.Detail)
        self.safety.assert_not_called()

    def test_ap_and_typed_reserve(self):
        """One moving AP cannot pay for the long path. Do not borrow an existing reserve."""
        self.c.victim.NumActionPointsForMoving = lambda:1
        self.keep("retained_exit_cost_or_ap")
        self.assertEqual("ap_exceeded", self.review.Detail)
        self.c.victim.ReserveActionPoints.append("overwatch")
        self.assertEqual("unsupported_order",self.compare_fresh().Reason)
        self.cache.BuildPathToTile.assert_called_once()

    def test_occupant(self):
        """Check the intermediate step even when the end remains empty."""
        self.f.world.AreOtherUnitsOnTile.side_effect = lambda p,_:p.Y==18
        self.keep("occupied_or_blast")
        self.review.APX_ContactEnvelope.AssessRoute.assert_not_called()

    def test_ready_blast(self):
        """The first step lies in a confirmed blast box, even though the endpoint is outside it."""
        self.f.add_prop(41,ready=True)
        self.keep("occupied_or_blast")
        self.assertTrue(self.review.HereTerrain.bReadyBlast)

    def test_intermediate_hazard(self):
        """A blocked tile interrupts the full timed path check before endpoint scoring."""
        self.hazard.side_effect = lambda _,p:p.Y==19
        self.keep("retained_exit_other_path_hazard")
        self.assertEqual("tile_hazard",self.review.Detail)
        self.assertEqual(6,self.hazard.call_count)
        self.assertIsNone(self.review.Away)

    def test_fragile_landing(self):
        """Even a nonlethal remaining contact can damage the support at the new location."""
        self.c.a.TileLocation.X = 28
        self.path[:] = [self.path[0]] + [tile(x,14,5) for x in range(27,38)]
        self.keep("exit_terrain")
        self.assertTrue(self.review.AwayTerrain.bExposedFloor)
        self.assertEqual((1,0),(self.review.Away.Approaching,self.review.Away.Threat()))

    def test_contact_and_shared_limits(self):
        """A newly visible group in the middle vetoes a retreat past the current contacts."""
        known = UCArray(self.c.f.visible + [ref(1)])
        self.keep("new_contact",ContactSnapshotUnits=known)
        self.assertEqual("revealed_native_geometry_los",self.review.Detail)
        self.assertEqual([ref(1)],self.review.APX_ContactEnvelope.AssessRoute.call_args.args[2])
        self.assertFalse(self.review.CheckContacts(known,True,13,128,256))
        self.assertEqual("detector_pair_budget",self.review.Detail)
        self.assertFalse(self.review.CheckContacts(known,False,128,128,256))
        self.assertFalse(self.review.CheckContacts(known,True,128,128,0))
        self.assertEqual("decision_budget",self.review.Detail)

    def test_shared_last_inspection(self):
        """One origin and 14 steps leave no inspection for the final floor."""
        self.budget.value = len(self.path)
        self.keep("exit_terrain")
        self.assertEqual(0,self.budget.value)
        self.assertIn("terrain_away=unknown",self.marker.call_args.args[1])

    def compare_fresh(self):
        """Read one comparison in isolation, separately from any order submission."""
        r = self.bind()
        r.Compare(self.driver,self.c.victim,7,self.d.action,0,self.c.f.visible,self.routes,self.f.snapshot,
                  False,self.c.f.visible,True,12,NS(value=48),15,128,256)
        return r

    def test_priorities(self):
        """Preserve urgent missions, rescues, team plans and the last soldier's separate comparison."""
        self.keep("controller", bAnyReadyObjective=True)
        with patch.object(self.plan,"ShouldEvacuate",return_value=True):
            self.assertEqual("evacuation",self.compare_fresh().Reason)
        del self.members[1:]
        self.assertEqual("unsupported_order",self.compare_fresh().Reason)
        for flags in (dict(LastSoldier=NS()),dict(bPairedFire=True),dict(RejectedContactFrame=self.c.frame)):
            self.assertIsNone(self.choose(**flags).ConeReview)
        self.d.ability.GetShotBreakdown.assert_not_called()

    def test_supported_shot(self):
        """Preserve triggered effects, incompatible costs and confirmed source benefits."""
        r, d = self.review, self.d
        r.Soldier, r.Visible, r.ShotName = self.c.victim, self.c.f.visible, "SniperStandardFire"
        for gate, value in ((r.APX_CombatPlanner.ReadBindReleaseThreshold,3),
                            (r.APX_CombatPlanner.GetKnownSourceBenefits,(1,0)),
                            (r.APX_CombatPlanner.GetKnownSourceBenefits,(0,1)),
                            (r.APX_ActionEconomy.HasVisibleRulerReaction,True)):
            with self.subTest(value=value):
                old = gate.return_value
                gate.return_value = value
                self.assertFalse(r.SupportedShot(d.ability,self.c.b))
                gate.return_value = old
        d.unit.perks.add("Quickdraw")
        self.assertFalse(r.SupportedShot(d.ability,self.c.b))
        d.unit.perks.clear()
        self.assertTrue(r.SupportedShot(d.ability,self.c.b))

    def test_stale_route(self):
        """A changed frame during reconstruction cannot issue either the rejected move or the old shot."""
        def replace_frame(_):
            """Simulate a history advance during the native path call."""
            self.c.history.GetCurrentHistoryIndex = lambda:8
            return True, self.path
        self.cache.BuildPathToTile.side_effect = replace_frame
        self.choose()
        self.move.assert_not_called()
        self.cast.assert_not_called()
        self.marker.assert_not_called()

    def test_final_owner_check(self):
        """A movement ability reassigned between evaluation and receipt causes one bounded retry."""
        self.marker.side_effect = lambda *_:setattr(self.c.objects[222],"OwnerStateObject",ref(63474))
        result = self.choose()
        self.assertEqual("retreat",self.review.Reason)
        self.assertIs(result.RejectedContactFrame,self.c.frame)
        self.cast.assert_not_called()
        self.move.assert_not_called()

    def test_final_team_check(self):
        """Losing local control after the read cancels the comparison and its dispatch."""
        self.marker.side_effect = lambda *_:setattr(self.c.rules,"GetLocalClientPlayerObjectID",lambda:88)
        self.choose()
        self.assertEqual("retreat",self.review.Reason)
        self.move.assert_not_called()
        self.cast.assert_not_called()

    def test_changed_shot_slot(self):
        """A possible kill retained by the comparison must still point to the same legal target."""
        self.c.b.stats["eStat_HP"] = 4
        replacement = NS(**vars(self.d.action))
        replacement.AvailableTargets = UCArray([NS(PrimaryTarget=ref(63506), AdditionalTargets=UCArray())])
        self.marker.side_effect = lambda *_:self.d.cache.AvailableActions.__setitem__(0,replacement)
        result = self.choose()
        self.assertEqual("shot_may_save",self.review.Reason)
        self.assertIs(result.RejectedContactFrame,self.c.frame)
        self.move.assert_not_called()
        self.cast.assert_not_called()

    def test_pistol_and_plain_shot(self):
        """Price the pistol as its own equipped source. Neither direct action needs a later shot."""
        d = self.d
        template = d.ability.GetMyTemplate()
        template.AbilityCosts[0].GetPointCost = lambda *_:1
        d.ability.GetMyTemplateName = lambda:"StandardShot"
        self.assertEqual("retreat",self.compare_fresh().Reason)
        d.ability.GetMyTemplateName = lambda:"PistolStandardShot"
        template.AbilityCosts[0].Class = "QuickdrawCost"
        _, _, hit, _, knock = template.AbilityTargetEffects
        hit.Class = "X2Effect_ApplyWeaponDamage"
        template.AbilityTargetEffects[:] = [hit,knock]
        d.item.InventorySlot = "secondary"
        with patch.object(d.live.X2TacticalGameRulesetDataStructures,"InventorySlotIsEquipped",
                          side_effect=lambda slot:slot=="secondary"):
            self.choose()
        self.assertEqual("retreat", self.review.Reason, self.marker.call_args)
        self.move.assert_called_once()
        self.assertIn("shot=PistolStandardShot", self.marker.call_args.args[1])
        self.assertFalse(d.reader.SupportsForecast(NS(GetMyTemplateName=lambda:"SniperStandardFire")))

    def test_ranged_lane_and_arm(self):
        """A third enemy can veto an otherwise useful retreat by exposing any single route step."""
        c = self.c
        gun = c.foe(63,20,16,5)
        gun.IsMeleeOnly = lambda:False
        self.plan.GetMeleeThreatReaches = self.plan.GetThreatWeights = lambda _,refs,out:out.extend([1]*len(refs))
        self.plan.CombinedExposure = lambda total,*_:total
        self.plan.ThreatRiskAtTile = lambda _,enemy,p,*args:12 if p.Y==16 else 0
        route = NS(InitialExposure=UCArray(), APX_MissionPlanner=self.plan, XCOMHISTORY=c.history,
                   XComGameState_Unit=lambda v:v, FMax=max, eStat_HP="hp")
        body = last.adapt(function_body(last.SOURCE,"StepExposure"))
        fn = compile_fragment("StepExposure","Soldier,Step,Known,Reaches,Weights",body,{})
        route.StepExposure = Mock(wraps=FunctionType(fn.__code__,vars(route)))
        self.review.NewLastSoldier = lambda:route
        self.keep("other_threat")
        self.assertEqual(4, route.StepExposure.call_count)
        self.review.APX_AidTiming.SawArm.return_value = True
        self.assertFalse(self.review.CheckRanged())
        self.review.APX_AidTiming.SawArm.assert_called_with(77,7,[63])
        self.assertEqual(4, route.StepExposure.call_count)

    def test_unsupported_preview(self):
        """Do not promote a route on a mismatched native damage range or missing ownership."""
        self.d.ability.GetDamagePreview.return_value = direct.offers.bounds(3,5)
        self.keep("unpriced")
        self.assertEqual(-1,self.review.ShotKill)
        self.assertTrue(self.review.Detail)
        self.assertNotIn("|",self.review.Detail)
        self.cache.BuildPathToTile.assert_not_called()

    def test_single_blue_exit(self):
        """One moving point remains. A shorter escape never queues an unconfirmed pistol follow-up."""
        self.pawn.GetMobility = lambda:14
        self.choose()
        self.move.assert_called_once()
        self.cast.assert_not_called()
        self.assertEqual((1,2), (self.review.MoveAP,self.review.ShotAP))

    def test_three_attackers(self):
        """A real elimination can leave a lethal pair. Recompute the subset before replacing the shot."""
        third = self.c.foe(63509,26,12,5)
        self.f.configure(third)
        self.c.b.stats["eStat_HP"] = 4
        self.choose()
        self.assertAlmostEqual(0.61,self.review.ShotKill)
        self.assertEqual((5,5), (self.review.SurvivingLow,self.review.SurvivingHigh))
        self.move.assert_called_once()

    def test_recorded_move(self):
        """Pair the real marker with one v145 receipt. Ignore stale, duplicate and historical markers."""
        self.choose()
        details = self.marker.call_args.args[1]
        receipt = "kind=move|move_planner=cone_retreat|unit=63480|x=26|y=27|z=5|history_before=7|accepted=true"
        self.check_report(receipt,details,"retreat","y=27","y=28")

    def test_recorded_shot(self):
        """An original target is required to attach a retained-shot comparison to an action."""
        self.c.b.stats["eStat_HP"] = 4
        self.keep("shot_may_save")
        receipt = "kind=action|ability=SniperStandardFire|ability_id=11|unit=63480|target=63507|accepted=true"
        self.check_report(receipt,self.marker.call_args.args[1],"shot_may_save","target=63507","target=63506")

    def check_report(self, receipt, details, reason, field, changed):
        """Run the public analyzer with the marker flushed after the receipt, as the recorder does."""
        record = direct.record
        log = "\n".join((record(1,"start","revision=mission-report-v145"),
                         record(2,"decision","turn=2|history=7"),record(3,"chosen",receipt),
                         record(4,"marker","kind=cone_retreat|details="+details)))
        duplicate = record(5,"marker","kind=cone_retreat|details="+details)
        for label, sample in (("current",log),("stale",log.replace("unit=63480 history=7","unit=63480 history=8")),
                              ("other",log.replace(field,changed,1)),("duplicate",log+"\n"+duplicate),
                              ("malformed",log+" unit=63480"),("archived",log.replace("v145","v144"))):
            with self.subTest(label=label):
                data = direct.LOG.analyze_logs([("Launch.log",sample)])
                row = data["sessions"][0]["decision_evidence"]["decisions"][0]
                self.assertEqual(label=="current", "cone_retreat" in row)
                if label=="current":
                    self.assertEqual(reason,row["cone_retreat"]["forecast"]["reason"])
                    self.assertIn("cone forecast "+reason,direct.LOG.human_summary(data))
                    self.assertNotEqual("matched_result",row["status"])


@unittest.skipUnless(os.getenv("APX_SDK_SOURCE_ROOT"), "requires private WOTC SDK")
class RetreatSDK(unittest.TestCase):
    """Cover the distinct stationary weapon effects used by the retreat comparison."""

    source = last.LastSoldierSDK.source

    def test_stationary_effects(self):
        """Confirm the sniper's stock and the pistol's ordinary hit against the installed factories."""
        common = self.source("X2Ability_WeaponCommon")
        rifle = function_body(common,"Add_SniperStandardFire")
        pistol = function_body(common,"Add_PistolStandardShot")
        for action in (rifle,pistol):
            self.assertIn("Template.AbilityToHitCalc = default.SimpleStandardAim",action)
            self.assertIn("ActionPointCost.bConsumeAllPoints = true",action)
            self.assertIn("Template.AddTargetEffect(KnockbackEffect)",action)
        self.assertIn("TargetVisibilityCondition.bAllowSquadsight = true",rifle)
        self.assertIn("ShredderDamageEffect()",rifle)
        self.assertIn("Template.AddTargetEffect(default.WeaponUpgradeMissDamage)",rifle)
        self.assertNotIn("WeaponUpgradeMissDamage",pistol)
        self.assertIn("Template.AddTargetEffect(WeaponDamageEffect)",pistol)
        self.assertIn("ReserveActionPoints.Length",
                      function_body(self.source("XComGameState_Unit"),"NumAllReserveActionPoints"))
