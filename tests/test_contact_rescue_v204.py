"""Cross-planner regressions for a risky entry, release, injury and last-survivor choices."""
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch
import os
import re
import unittest

import test_aid_exposure_v94 as exposure
import test_bind_reload_v97 as bind
import test_cone_terrain as terrain
import test_contact_choice_v139 as contact
import test_opening_readiness as opening
import test_standard_shot_v143 as standard
import test_sweep_reserve as reserve
from test_live_unit_stats import UCArray
from test_mission_damage import DAMAGE
from test_routine_contact_budget_v55 import CLASSES, MISSION, compile_fragment
from test_ui_gating import function_body
from uc_math import load_uc_function


def method(kind, name, args, env, setup="", changes=()):
    """Expose SDK boundaries to production UC bodies, adapting output parameters locally."""
    body = function_body(reserve.source(kind), name)
    body = re.sub(r"class'(?:APX_)?(\w+)'\.static\.", r"\1.", body)
    body = body.replace("foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', ", "foreach Units(")
    for old, new in changes:
        body = body.replace(old, new)
    return compile_fragment(name, args, setup + body, env)


def ref(number):
    """Build a native object reference."""
    return NS(ObjectID=number)


class EntryAndAid(unittest.TestCase):
    """Ensure every new comparison retains the player's authority and current context."""

    def test_pistol_is_not_two_shooters(self):
        """Pass a full two-target contact through actual allocation, rank and route identity."""
        f = opening.OpeningChoice()
        f.setUp()
        f.additional(opening.tile(5))
        s = f.s
        s.lanes[1, False, 25] = 1
        lanes = s.env["Poison"].OpeningShotLanes
        original = lanes.side_effect

        def typed(unit, position, threats, stationary, remaining):
            """Expose the cost of the unfunded primary alongside the affordable pistol."""
            result = original(unit, position, threats, stationary, remaining)
            return result if stationary else (*result, 0, 2)

        lanes.side_effect = typed
        api = contact.comparison()
        candidate = f.propose(1, approach=api)
        self.assertIn("full_ap_gap=3", candidate.evidence)
        self.assertTrue(api.NeedsFormation(1, 2, 1))
        for args in ((1, 1, 1), (2, 2, 1), (1, 2, 0)):
            self.assertFalse(api.NeedsFormation(*args))
        path = UCArray([1, 2, 3])
        self.assertTrue(api.SameRoute(path, path))
        for other in ([1], [1, 3], [1, 4, 3]):
            self.assertFalse(api.SameRoute(path, UCArray(other)))
        s.lanes[2, True, 10] = 1
        self.assertIn("full_ap_gap=0", f.propose(1).evidence)

    def test_hold_yields_to_deadline_or_second_route(self):
        """Run the controller switch with a legal stance and then invalidate individual guards."""
        text = reserve.MAIN
        branch = text[text.rindex("if (bHavePlan && bMove && bSelectedRoute && BestUnit != none && BestMovePlanner"):]
        branch = branch[:branch.index("if (SweepOptions.Length > 0")]
        branch = re.sub(r"class'APX_\w+'.static.", "", branch)
        branch = branch.replace('Marker("formation_hold", "unit=" $ BestUnit.ObjectID @ "reason=unsupported_red_entry")',
                                'Marker("formation_hold", BestUnit.ObjectID)')
        env = dict(MeaningfulActionsThisTurn=1, bHavePlan=True, BestUnit=ref(4), FormationArm=NS(UnitID=4,Path=UCArray([1,2]),ArmAction=ref(7),TargetIndex=0),
                   BestMovePlanner="mission", SameRoute=contact.comparison().SameRoute,
                   BestPath=UCArray([1,2]), bPreContactChoice=False, bPreContactPoisonPrepared=False,
                   bContactReactionSelected=False, ContactOpening=object(), bSquadOverwatchSafe=True, bCombatThreats=False,
                   bAnyReadyObjective=False, bSquadUrgentHealAvailable=False, CivilianMargin=-1,
                   bPatrolActive=False, PatrolAmbushPlanner=NS(HasActiveStaging=lambda:False), HasActiveMissionDeadline=lambda:False,
                   HasBleedingSquadmate=lambda _:False, ShouldEvacuate=lambda _:False, HasAmbushStationaryHazard=lambda _:False,
                   Approach=NS(CurrentMap=lambda:True), CanUseAction=lambda *args:True,
                   BestLocations=UCArray(), RoutineOverwatch=Mock(), MissionRecorder=Mock())
        for change in ({}, dict(HasActiveMissionDeadline=lambda:True), dict(CivilianMargin=0),
                       dict(BestPath=UCArray([1,3])), dict(bPreContactChoice=True), dict(CanUseAction=lambda *args:False)):
            choose = compile_fragment("Review", "bMove,bSelectedRoute", branch + "return bMove;", {**env, **change})
            self.assertEqual(bool(change), choose(True, True))
        env["MissionRecorder"].Marker.assert_called_once_with("formation_hold", 4)
        env["MeaningfulActionsThisTurn"] = 0
        delay = compile_fragment("FirstHold", "bMove,bSelectedRoute", branch + "return bEntryDelay;", env)
        self.assertTrue(delay(True, True))

    def test_verified_sustain_and_open_lane(self):
        """Use a loaded sustain, then change victim HP and reject a worsening exposure."""
        f = bind.BindReloadTests()
        f.setUp()
        view = f.option
        self.assertIsNotNone(view.FindSource(f.s, f.f.visible))
        view.VictimHealth = view.TickDamage
        urgent = view.LaneValue(12, 12, 3)
        view.VictimHealth += 1
        self.assertGreater(urgent, view.LaneValue(12, 12, 3))
        self.assertLess(view.LaneValue(12, 13, 3), 0)
        self.assertLess(view.LaneValue(12, 10, 0), 0)

    def test_only_the_sustaining_source_loses_credit(self):
        """The linked crush ignores defense. A second attack remains a genuine risk."""
        f = exposure.AidExposureTests()
        f.setUp()
        view = f.capture()
        squad = f.fx
        link = NS(bRemoved=False, ApplyEffectParameters=NS(TargetStateObjectRef=ref(squad.source.ObjectID),
                  SourceStateObjectRef=ref(21)), GetX2Effect=lambda:NS(SustainedAbilityName="BindSustained"))
        squad.source.GetUnitAffectedByEffectState = lambda _:link
        self.assertEqual(0, view.RiskAt(squad.source, 0, squad.visible))
        squad.objects[22] = NS(ObjectID=22, bRemovedFromPlay=False)
        with patch.object(view.APX_CombatPlanner, "IsVisibleHostile", return_value=True):
            view.Threatens = lambda *args: True
            self.assertGreater(view.RiskAt(squad.source, 0, UCArray([ref(21),ref(22)])), 0)
        link.bRemoved = True
        self.assertFalse(view.SustainingCrush(squad.source, squad.enemy))

    def test_last_treatment_charges_and_ownership(self):
        """An empty kit, a dead carrier or another player's charge cannot replace a live medic."""
        kit = NS(ObjectID=81,bRemoved=False,Ammo=1)
        heal = NS(bRemoved=False,OwnerStateObject=ref(1),GetMyTemplateName=lambda:"MedikitHeal",
                  GetSourceWeapon=lambda:kit,SourceWeapon=ref(81))
        drone = NS(bRemoved=False,OwnerStateObject=ref(2),GetMyTemplateName=lambda:"GremlinHeal",GetCharges=lambda:1)
        roster = [NS(ObjectID=i,Abilities=UCArray([ref(i)]),GetAssociatedPlayerID=lambda:7,able=True) for i in (1,2)]
        env = dict(XCOMHISTORY=NS(GetGameStateForObjectID={1:heal,2:drone}.get), Units=roster,
                   XComGameState_Ability=lambda a:a,SquadPlanner=NS(IsLocalSoldier=lambda u,p:u.able))
        env["CarriesTreatment"] = method("MedicalApproach","CarriesTreatment","Soldier",env)
        last = method("MedicalApproach","HasLastKit","Soldier",env)
        self.assertFalse(last(roster[0]))
        roster[1].able = False
        self.assertTrue(last(roster[0]))
        heal.OwnerStateObject = ref(3)
        self.assertFalse(last(roster[0]))
        heal.OwnerStateObject = ref(1)
        kit.Ammo = 0
        self.assertFalse(last(roster[0]))


class EnvironmentAndAim(unittest.TestCase):
    """Check collateral landing costs, a secure grenade and current shooter effects."""

    @classmethod
    def setUpClass(cls):
        """Compile each native fixture once for this group."""
        terrain.TerrainTests.setUpClass()
        standard.StandardShotTests.setUpClass()

    def test_blast_and_floor(self):
        """Observe a live adjacent prop once and measure depth without declaring fall damage."""
        f = terrain.TerrainTests()
        f.setUp()
        t = f.reader()
        t.XComDestructibleActor = lambda a:a
        t.XWORLD.IsTileOutOfRange = lambda _:False
        prop = NS(bDeleteMe=False,Toughness=NS(bInvincible=False),ObjectID=31,Health=1,
                  HasRadialDamage=lambda:True,IsInState=lambda _:False)
        t.XWORLD.GetActorsOnTile = lambda *args:UCArray([prop])
        tile = NS(X=4,Y=2,Z=5)
        self.assertEqual(31,t.AdjacentBlast(tile))
        self.assertEqual((4,2), (tile.X,tile.Y))
        self.assertEqual((0,18,42),tuple(t.BlastCost(n,4) for n in (0,1,2)))
        t.Intel.CanPlanAtTile = lambda *args:True
        t.XWORLD.IsFloorTile = lambda p:p.Z == 1
        self.assertEqual(1,t.FloorBelow(ref(1),tile))
        self.assertEqual(21,t.DropCost(ref(1),tile))
        t.XWORLD.TileHasFloorThatIsDestructible = lambda _:True
        t.XCOMHISTORY.GetGameStateForObjectID = lambda _:NS(IsAlive=lambda:True,bRemoved=False,bRemovedFromPlay=False)
        t.LandingWitness = lambda *args:2
        soldier = NS(IsEnemyUnit=lambda enemy:True)
        self.assertEqual(39,t.ApproachTerrainCost(soldier,tile,UCArray([ref(9)])))
        prop.Health = 0
        self.assertEqual(0,t.AdjacentBlast(tile))
        t.Intel.CanPlanAtTile = lambda *args:False
        self.assertEqual(12,t.DropCost(soldier,tile))

    def test_grenade_only_recovers_its_cost(self):
        """Compare a safe lethal minimum to the same legal target and a lethal stock."""
        credit = load_uc_function(CLASSES/"APX_AreaAttackPlanner.uc","FinisherCredit")
        row = NS(AvailableCode="AA_Success", bInputTriggered=True, bFreeAim=False, AbilityObjectRef=ref(15),
                 AvailableTargets=UCArray([NS(PrimaryTarget=ref(20))]))
        shot = NS(OwnerStateObject=ref(1),GetMyTemplateName=lambda:"StandardShot",GetShotBreakdown=lambda *a:60,
                  GetMyTemplate=object,GetSourceWeapon=object)
        stock = NS(ReadNominalMissDamage=lambda *args:1)
        env = dict(XCOMHISTORY=NS(GetGameStateForObjectID=lambda _:shot),TACTICALRULES=NS(GetGameRulesCache_Unit=lambda *a:True),
                   XComGameState_Ability=lambda a:a,RepositionPlanner=stock,eStat_HP=1,eStat_ShieldHP=0,Max=max,
                   new_cache=lambda:NS(AvailableActions=UCArray([row])))
        read = method("AreaAttackPlanner","BestDirectAim","Soldier,Victim",env,"Cache=new_cache(); Breakdown=none;")
        s, v = NS(ObjectID=1,GetReference=lambda:ref(1)), NS(ObjectID=20,GetCurrentStat=lambda stat:3*stat)
        self.assertEqual(100, 85+credit(3,3,read(s,v)))
        for args in ((2,3,60),(3,4,60),(3,3,90),(3,3,-1)):
            self.assertEqual(0,credit(*args))
        stock.ReadNominalMissDamage = lambda *a:3
        self.assertEqual(-1,read(s,v))
        self.assertEqual(18,credit(3,3,5))

    def test_live_shot_uses_one_aim_table(self):
        """Apply a defense-only GREMLIN and one normal poison tick to a stationary shooter."""
        f = standard.StandardShotTests()
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.assertEqual("", f.begin())
        self.assertTrue(f.price())
        baseline = f.store.StandardKill
        aid = f.add_passive(f.unit,"AidProtocol","AidProtocol")
        aid.GetX2Effect().WatchRule = "begin"
        aid.StatChanges = UCArray([NS(StatType="defense",ModOp="add")])
        self.assertEqual("", f.begin())
        poison = f.add_passive(f.unit,"PersistentStatChange","Poisoned")
        poison.confirmed = poison.ObjectID
        effect = poison.GetX2Effect()
        effect.WatchRule, effect.bCanTickEveryAction, effect.bRemoveWhenSourceDies = "begin",True,False
        effect.ApplyOnTick = UCArray([object()])
        template = f.unit.GetMyTemplate()
        template.bCanTickEffectsEveryAction = False
        self.assertEqual("", f.begin())
        self.assertTrue(f.price())
        self.assertEqual(baseline, f.store.StandardKill)
        template.bCanTickEffectsEveryAction = True
        self.assertIn("shot_blocker=X2Effect_PersistentStatChange/Poisoned",f.begin())
        tempo = load_uc_function(MISSION,"PoisonLaneTempo")
        self.assertEqual(3,tempo(1,1,91,20,10))
        for args in ((0,1,90,20,10),(-1,1,90,20,10),(1,0,90,20,10),(1,1,90,20,20)):
            self.assertEqual(0,tempo(*args))


class Readiness(unittest.TestCase):
    """Check resources before a reload, a rescue or a second reserve action."""

    def test_reload_orders(self):
        """A low magazine pair can afford reload then fire only with a real primary offer."""
        item = NS(Ammo=1,GetClipSize=lambda:4,OwnerStateObject=ref(4),bRemoved=False)
        soldier = NS(ObjectID=1, GetItemInSlot=lambda _:item,GetAssociatedPlayerID=lambda:7,IsConcealed=lambda:False,
                     NumActionPoints=lambda _:2)
        partner = NS(ObjectID=4,GetItemInSlot=lambda _:item)
        mission = NS(HasActiveMissionDeadline=lambda:False,HasBleedingSquadmate=lambda _:False,
                     CanAttackWithActionPoints=lambda shot,unit,points:points == ["standard"])
        economy = NS(HasVisibleRulerReaction=lambda *args:False, ProjectAfterAction=lambda a,u,p:p.append("standard") is None)
        env = dict(Units=[soldier,partner],eInvSlot_PrimaryWeapon=1,XCOMHISTORY=NS(GetCurrentHistoryIndex=lambda:22),
                   SquadPlanner=NS(IsLocalSoldier=lambda *args:True),ActionEconomy=economy,MissionPlanner=mission,
                   ReaderFactory=lambda:NS(ReadShot=lambda *args:ref(7)), ReadReloadPointCost=lambda *args:1)
        env["AnotherLowMagazine"] = method("CombatPlanner","AnotherLowMagazine","Soldier",env)
        can = method("CombatPlanner","CanStageReload","Soldier,Reload,Cache,Enemies",env,
                     "Total=1; Standard=1; Points=['standard'];",(("new class'APX_BindReload'", "ReaderFactory()"),))
        row = NS(AvailableCode="AA_Success", AbilityObjectRef=ref(7), bInputTriggered=True, bFreeAim=False,
                 AvailableTargets=UCArray([ref(2)]))
        cache = NS(UnitObjectRef=ref(1), LastUpdateHistoryIndex=22, AvailableActions=UCArray([row]))
        args = soldier,ref(10),cache,UCArray([ref(2)])
        self.assertTrue(can(*args))
        for obj,key,value in ((soldier,"NumActionPoints",lambda _:1),(partner,"GetItemInSlot",lambda _:None),
                              (row,"AvailableCode","AA_NoTargets"),(cache,"LastUpdateHistoryIndex",21),
                              (mission,"CanAttackWithActionPoints",lambda *a:False),
                              (economy,"HasVisibleRulerReaction",lambda *a:True),(item,"Ammo",2)):
            with patch.object(obj,key,value):
                self.assertFalse(can(*args))

    def test_rescue_window(self):
        """Trace a disappearing kit, a one-turn patient and a possible pickup in a legal zone."""
        place = NS(X=4,Y=2,Z=3)
        zone = NS(IsUnitInEvacZone=lambda _:False,CenterLocation=place,bMissionPlaced=False)
        zones = NS(GetEvacZone=lambda _:zone,GetEvacMinMax=lambda *args:None)
        cache = NS(UpdateTileCacheIfNeeded=Mock(),IsTileReachable=lambda t:t.X == 4)
        soldier = NS(ObjectID=1,GetVisualizer=lambda:NS(m_kReachableTilesCache=cache),FindAbility=lambda _:ref(21))
        patient = NS(ObjectID=2,GetBleedingOutTurnsRemaining=lambda:1)
        combat = NS(IsRescuePatient=lambda actor,victim:True, GetReadyStabilizeAbility=lambda *args:None)
        env = dict(Units=[patient],eTeam_XCom=1,XComGameState_EvacZone=zones, XGUnit=lambda x:x,NS=NS,place=place,
                   X2TargetingMethod_EvacZone=NS(ValidateEvacTile=lambda *args:True),
                   XCOMHISTORY=NS(GetGameStateForObjectID=lambda key:ref(key)),XComGameState_Ability=lambda a:a,
                   CombatPlanner=combat, HasNativeTargetNow=lambda s,p,a:a.ObjectID == 21)
        loops = [(f"for ({i} = Low.{i}; {i} <= High.{i}; ++{i})", f"for {i} in range(Low.{i},High.{i}+1)")
                 for i in "XYZ"]
        reach = method("MedicalApproach","EvacReach","Soldier",env,
                       "High=place; Low=place; Tile=NS(); FloorFlag=0;",loops)
        self.assertEqual("in_cache",reach(soldier))
        with patch.object(cache,"IsTileReachable",lambda t:False):
            self.assertEqual("outside_cache",reach(soldier))
        with patch.object(zone,"IsUnitInEvacZone",lambda s:True):
            self.assertEqual("inside",reach(soldier))
        zones.GetEvacZone = lambda _:None
        env["EvacReach"] = reach
        record = method("MedicalApproach","RecordRescueWindow","Recorder,Soldier,ApproachID",env,changes=(
            ('Recorder.Marker("rescue_window", ', 'Detail = '),('Patient, Carry)));','Patient, Carry)); Recorder.Marker("rescue_window",Detail);')))
        logger = Mock()
        record(logger,soldier,0)
        self.assertIn("turns=1 stabilize=no_ready_tool evac=no_zone carry_now=True",logger.Marker.call_args.args[1])
        combat.GetReadyStabilizeAbility = lambda *a:ref(5)
        record(logger,soldier,0)
        self.assertIn("no_confirmed_route_in_time",logger.Marker.call_args.args[1])
        record(logger,soldier,2)
        self.assertIn("approach_recheck",logger.Marker.call_args.args[1])

    def test_allowance_reason(self):
        """Separate replayed history, an already armed actor and missing progress."""
        f = reserve.WindowTests()
        f.setUp()
        self.assertEqual("unused",f.window.LastGate)
        for args, accepted, gate in (((10,4),False,"same_frame"), ((11,4),False,"spent_actor"),
                                     ((11,4,100),True,"next_actor"), ((12,5),False,"requires_movement")):
            self.assertEqual(accepted,f.check(*args))
            self.assertEqual(gate,f.window.LastGate)

    def test_detour_needs_an_open_forward_exit(self):
        """A wall, another level or lack of future progress invalidates the lateral hint."""
        world = NS(IsAdjacentTileBlocked=lambda *a:False)
        env = dict(XWORLD=world,TileDistance=lambda a,b:abs(a.X-b.X),
                   SweepLocalProgress=load_uc_function(MISSION,"SweepLocalProgress"))
        check = method("MissionPlanner","OpensSweepEdge","Tile,Samples,FirstGoal,SecondGoal,StartFirst,StartSecond",env)
        tile = NS(X=0,Z=1)
        for x,z,wall,expected in ((1,1,False,True),(1,1,True,False),(1,2,False,False),(-1,1,False,False),(3,1,False,False)):
            world.IsAdjacentTileBlocked = Mock(return_value=wall)
            self.assertEqual(expected,check(tile,UCArray([NS(X=x,Z=z)]),NS(X=9),NS(X=10),9,10))


class Evidence(unittest.TestCase):
    """Distinguish reliable receipts from unresolved observations and SDK-specific rules."""

    def test_reaction_ownership(self):
        """One observed reaction can inherit an accepted arm across a teammate's decision."""
        arm = dict(event="result",source_scope="friendly",source=4,seq=1,turn=3,history=438,
                   ability="Overwatch",ability_id=20,decision=5)
        shot = dict(arm,seq=4,history=493,decision=6,ability="OverwatchShot",ability_id=22)
        other = dict(arm,source=6,seq=2,history=439)
        window = dict(status="fired",shots=[shot],arm_seq=1)
        records = [arm,other,shot]
        self.assertEqual({4:438},DAMAGE.reaction_receipts(records,[window]))
        self.assertEqual(438,list(DAMAGE.friendly_origins(records,[window]))[-1]["arm_history"])
        for gap in (dict(event="phase",phase="manual"),dict(event="unit_control",unit=4),dict(arm,seq=3)):
            self.assertFalse(DAMAGE.reaction_receipts([arm,gap,shot],[window]))
        for change in (dict(manual_phase=True),dict(status="expired")):
            self.assertFalse(DAMAGE.reaction_receipts(records,[dict(window,**change)]))

    def test_destructible_identity(self):
        """Retain two event IDs on one object, but keep a second source separate."""
        base = dict(parent_history=40,source_ref=71,cause_ref=9,radial=True,terrain_event=1)
        events = [base,dict(base,terrain_event=2),dict(base,source_ref=72,terrain_event=3)]
        destroyed = {41:[71,72]}
        self.assertEqual([dict(parent=40,object_id=71,cause=9,events=[1,2]),
                          dict(parent=40,object_id=72,cause=9,events=[3])],
                         DAMAGE.radial_candidates(events,42,set(),destroyed)["radial_candidates"])
        self.assertEqual({},DAMAGE.radial_candidates(events,42,{41},destroyed))
        self.assertEqual({},DAMAGE.radial_candidates(events,42,set(),{}))

    @unittest.skipUnless(os.environ.get("APX_SDK_SOURCE_ROOT"), "Private WOTC and TLE source required")
    def test_legacy_revival_does_not_refund_points(self):
        """Follow Central's exception through knockout, scoring and native restoration."""
        root = Path(os.environ["APX_SDK_SOURCE_ROOT"])
        tle = root/"TLE/Classes"
        if not (tle/"X2Characters_TLE_Characters.uc").exists():
            self.skipTest("TLE template source absent")
        sdk = root/"XComGame/Classes"
        template = (tle/"X2Characters_TLE_Characters.uc").read_text(encoding="cp1252")
        central = template.split("'NarrativeCentral'",1)[1].split("return CharTemplate",1)[0]
        self.assertIn("bCanBeRevived = true",central)
        self.assertIn("'LadderUnkillable'",central)
        self.assertIn("'KnockoutSelf'",(tle/"X2Ability_TLE_Abilities.uc").read_text(encoding="cp1252"))
        score = (sdk/"XComGameState_LadderProgress.uc").read_text(encoding="cp1252")
        self.assertIn("OnUnitKilled(",function_body(score,"OnUnitUnconscious"))
        self.assertIn("CumulativeScore -= SoldierScoring.WoundedBonus",function_body(score,"OnUnitKilled"))
        clear = function_body((sdk/"X2StatusEffects.uc").read_text(encoding="cp1252"),"UnconsciousEffectRemoved")
        self.assertIn("ClearUnitValue('LadderKilledScored')",clear)
        self.assertNotIn("CumulativeScore",clear)
        self.assertIn("bCanBeRevived",(sdk/"X2Condition_RevivalProtocol.uc").read_text(encoding="cp1252"))

    def test_skip_is_not_a_safe_forecast(self):
        """Pass a bleeding-priority route through the production marker and full ZIP reader."""
        import test_patrol_trace as report
        env = dict(Intel=NS(EnableFullIntel=True),HasAmbushStationaryHazard=lambda _:False,
                   MissionPlanner=NS(HasActiveMissionDeadline=lambda:False,ShouldEvacuate=lambda s:False,
                                     HasBleedingSquadmate=lambda s:True),
                   MissionRecorder=NS(RouteTiles=lambda p:report.PLAN))
        describe = method("Controller","SkippedField","Soldier,Path,Planner,HistoryIndex,bPatrol,bPriority",env,
                          changes=(("class'APX_FullIntel'.default.","Intel."),))
        path = UCArray([NS(X=x,Y=y,Z=z) for x,y,z in ((-1,3,1),(3,5,0),(4,5,0))])
        detail = describe(ref(7),path,"mission",10,False,False)
        entries = [report.D1, "marker|kind=tile_contact_skip|details="+detail, report.ORDER,
                   report.ACTOR+report.PLAN, report.RESULT+"|ability_id=15","marker|kind=autoplay_stop",report.END]
        _, data = report.cli(report.render([(0,report.START.replace("101","204"))]+[(1,row) for row in entries]))
        result = data["sessions"][0]["decision_evidence"]["decisions"][0]["movement_review"]
        self.assertIsNone(result["forecast"])
        self.assertEqual("True",result["forecast_skipped"]["bleeding"])
