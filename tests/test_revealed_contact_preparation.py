"""Exercise the selected contact route, stock reaction preview and controller ordering."""

import re
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock

import test_routine_contact_budget_v55 as ROUTES
from test_live_unit_stats import UCArray
from test_ui_gating import function_body
from test_recorder_terminal_limit_v52 import uc_concat

CONTROLLER = ROUTES.CONTROLLER.read_text()
SQUAD = (ROUTES.CLASSES / "APX_SquadPlanner.uc").read_text()


def bindings(body):
    """Expose native class calls and scalar out parameters to the fixture."""
    body = re.sub(r"class'APX_(\w+)'\.(?:static|default)\.", r"\1.", body)
    body = body.replace("class'Helpers'.static.", "Helpers.")
    return body


class RevealedContactPreparationTests(unittest.TestCase):
    """Run the actual decision fragment with controlled native caches and rays."""

    def setUp(self):
        """Give a scout, three partners and one hostile distinct weapons and AP."""
        self.scout, self.ranger, self.grenadier, self.sniper = (
            self.soldier(1, 2), self.soldier(2, 2), self.soldier(3, 2), self.soldier(4, 2))
        self.enemy = NS(ObjectID=42, UnitSize=1, TileLocation=13, bRemoved=False, bRemovedFromPlay=False,
                        IsAlive=lambda: True, IsCivilian=lambda: False, IsIncapacitated=lambda: False)
        self.soldiers = (self.scout, self.ranger, self.grenadier, self.sniper)
        self.actors = {unit.ObjectID: unit for unit in (*self.soldiers, self.enemy)}
        self.native_actions = {}
        self.hidden = set()
        self.out_of_range = set()
        self.unsafe = set()
        self.recheck = Mock(return_value=True)
        self.ray = Mock(side_effect=self.trace)
        self.cache = Mock(side_effect=self.read_cache)
        self.add_reaction(self.ranger, 22, "Overwatch", 4, 1)
        self.add_reaction(self.grenadier, 23, "Overwatch", 3, 1)
        self.add_reaction(self.sniper, 24, "SniperRifleOverwatch", 10, 2)
        self.add_reaction(self.sniper, 25, "PistolOverwatch", 2, 1)
        self.history = NS(GetGameStateForObjectID=self.actors.get, GetCurrentHistoryIndex=lambda: 97,
                          Roster=lambda: self.soldiers)
        self.environment = dict(
            XCOMHISTORY=self.history,
            TACTICALRULES=NS(GetGameRulesCache_Unit=self.cache,
                             VisibilityMgr=NS(GetVisibilityInfoFromRemoteLocation=self.ray)),
            XComGameState_Ability=lambda ability: ability, XComGameState_Unit=lambda unit: unit,
            GameRulesCache_Unit=NS, NS=NS, UCArray=UCArray, X2AbilityCost_ActionPoints=lambda cost: cost,
            X2WeaponTemplate=lambda template: template, float=float, int=int, Max=max, FMax=max, Min=min,
            INDEX_NONE=-1, CombatPlanner=NS(FindSelfTarget=lambda *_: 0,
                ResolveStockReactionShot=lambda _, ability: ability.reaction,
                IsReclaimableControlledSquadmate=lambda *_: False,
                OverwatchAbilities=UCArray(["Overwatch", "SniperRifleOverwatch", "PistolOverwatch"])),
            HasAmbushShotAmmo=lambda _, shot: shot.loaded,
            IsAmbushReactionTarget=lambda *_: False,
            AmbushMoveTargetAllowed=lambda *_: True,
            Helpers=NS(IsUnitInRangeFromLocations=lambda soldier, *_: soldier.ObjectID not in self.out_of_range),
            Square=lambda x: x * x, METERSTOUNITS=lambda x: x, X2AbilityTarget_Single=lambda style: style,
            SquadPlanner=NS(IsLocalSoldier=lambda unit, player: unit in self.soldiers and player == 915),
            HasAmbushStationaryHazard=lambda unit: unit.ObjectID in self.unsafe,
            CanUseAction=self.recheck, InStr=lambda text, key: text.find(key),
            Len=len, Mid=lambda text, start: text[start:], Left=lambda text, count: text[:count],
        )
        self.bind_readers()

    @staticmethod
    def soldier(identity, points):
        """Create an unconcealed local soldier with the requested action budget."""
        unit = NS(ObjectID=identity, UnitSize=1, TileLocation=identity, points=points,
                  GetReference=lambda: identity, GetAssociatedPlayerID=lambda: 915,
                  IsAbleToAct=lambda: True, IsConcealed=lambda: False, IsEnemyUnit=lambda _: True,
                  NumAllReserveActionPoints=lambda: 0, GetVisibilityRadius=lambda: 250)
        unit.NumActionPoints = lambda: unit.points
        return unit

    def add_reaction(self, unit, identifier, name, damage, cost):
        """Expose a legal self-targeted arm action and its owned weapon's reaction."""
        weapon = NS(BaseDamage=NS(Damage=damage))
        style = NS(ValidatePrimaryTargetOptionFromRemoteLocation=lambda *_: True)
        shot = NS(loaded=True, GetSourceWeapon=lambda: NS(GetMyTemplate=lambda: weapon),
                  GetMyTemplate=lambda: NS(AbilityTargetStyle=style),
                  GetValidWeaponRange=lambda *_: (0, 250))
        arm = NS(OwnerStateObject=unit, GetMyTemplateName=lambda: name, reaction=shot,
                 GetMyTemplate=lambda: NS(AbilityCosts=UCArray([NS(GetPointCost=lambda *_: cost)])))
        action = NS(AvailableCode="AA_Success", bInputTriggered=True, bFreeAim=False,
                    AbilityObjectRef=NS(ObjectID=identifier), AvailableTargets=UCArray([unit]))
        self.actors[identifier] = arm
        self.native_actions.setdefault(unit.ObjectID, UCArray()).append(action)

    def trace(self, shooter, tile, target, info):
        """Return the native direct ray double, with an independent occlusion switch."""
        self.assertEqual(self.enemy.ObjectID, target)
        self.assertEqual(shooter, tile)
        info.bClearLOS = shooter not in self.hidden
        info.bVisibleDefaultToDefault = info.bClearLOS
        info.bBeyondSightRadius = info.bConcealedTrace = False
        info.DefaultTargetDist = 90
        return True

    def read_cache(self, identity, cache):
        """Return freshly legal native actions, excluding unaffordable arming orders."""
        soldier = self.actors[identity]
        cache.AvailableActions = UCArray(action for action in self.native_actions.get(identity, [])
            if self.actors[action.AbilityObjectRef.ObjectID].GetMyTemplate().AbilityCosts[0].GetPointCost() <= soldier.points)
        return True

    def bind_readers(self):
        """Translate the actual UE3 lane, AP ranking and controller support loops."""
        env = self.environment
        body = bindings(function_body(SQUAD, "ReadAmbushMoveLane"))
        body = "Visibility = NS(); MinRange = 0; MaxRange = 0;" + body
        body = body.replace("Shot.GetValidWeaponRange(", "MinRange, MaxRange = Shot.GetValidWeaponRange(")
        body = re.sub(r"\)\.\s+ValidatePrimaryTargetOptionFromRemoteLocation",
                      ").ValidatePrimaryTargetOptionFromRemoteLocation", body)
        body = re.sub(r"return (\w+);", r"return (\1, RemainingLOS, ProbeStatus);", body)
        env["ReadAmbushMoveLane"] = ROUTES.compile_fragment("ReadAmbushMoveLane",
            "Soldier,Enemy,Tile,Shots,RemainingLOS,ProbeStatus", body, env)
        body = bindings(function_body(SQUAD, "RevealedContactReactionValue"))
        body = "ProbeStatus = 0; Shots = UCArray();" + body
        body = re.sub(r"if \(ReadAmbushMoveLane\((.*?)\) == none\)",
                      r"Lane, RemainingLOS, ProbeStatus = ReadAmbushMoveLane(\1); if (Lane == none)", body)
        body = re.sub(r"return ([^;]+);", r"return (\1, RemainingLOS);", body)
        env["RevealedContactReactionValue"] = ROUTES.compile_fragment("RevealedContactReactionValue",
            "Soldier,Enemy,Shot,PointCost,RemainingLOS", body, env)
        body = bindings(function_body(SQUAD, "FindOverwatch"))
        body = "Cache = NS(); Reaction = none; APCost = none;" + body
        body = body.replace("foreach Ability.GetMyTemplate().AbilityCosts(Cost)",
                            "Costs = Ability.GetMyTemplate().AbilityCosts; foreach Costs(Cost)")
        body = body.replace("Value = RevealedContactReactionValue(", "Value, RemainingLOS = RevealedContactReactionValue(")
        body = re.sub(r"return ([^;]+);", r"return (\1, Action, TargetIndex, PointCost, RemainingLOS, ReactionValue);", body)
        env["SquadPlanner"].FindOverwatch = ROUTES.compile_fragment("FindOverwatch",
            "Soldier,Action,TargetIndex,PointCost,Enemy,bContactPreview,RemainingLOS,ReactionValue", body, env)
        body = bindings(function_body(CONTROLLER, "ChooseRevealedContactReaction"))
        body = "Scanned = 0; Candidate = none; SelfIndex = -1; PointCost = 0; Value = 0;" + body
        body = body.replace("foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Soldier)",
                            "Roster = XCOMHISTORY.Roster(); foreach Roster(Soldier)")
        body = body.replace("if (++Scanned > 96", "Scanned += 1; if (Scanned > 96")
        body = re.sub(r"if \(!SquadPlanner.FindOverwatch\((.*?)\) \|\|",
                      r"Found, Candidate, SelfIndex, PointCost, LocalLOS, Value = SquadPlanner.FindOverwatch(\1); if (!Found ||",
                      body, flags=re.S)
        body = re.sub(r"return ([^;]+);",
            r"return (\1,RemainingLOS,Supporter,ArmAction,ArmTarget,ReadySupport,ArmCost,ArmValue);", body)
        env["ChooseRevealedContactReaction"] = ROUTES.compile_fragment("ChooseRevealedContactReaction",
            "Opener,ContactUnits,ContactSlot,HistoryIndex,RemainingLOS,Supporter,ArmAction,ArmTarget,ReadySupport,ArmCost,ArmValue",
            body, env)
        env["RevealedOpeningSlot"] = ROUTES.compile_fragment("RevealedOpeningSlot", "Evidence",
            function_body(CONTROLLER, "RevealedOpeningSlot"), env)

    def decide(self, deadline=False, spent=False, pressure_phase=0, los=40, slot=2):
        """Run the production post-planning comparison and return the dispatched kind."""
        recorder = NS(QueueRoutineOverwatchMarker=Mock())
        env = dict(self.environment, CanUseMove=lambda *_: True, MissionRecorder=recorder,
                   RoutineOverwatch=NS(ExcludeFromStreak=Mock()),
                   string=str, Join=lambda *parts: "".join(map(str, parts)), CivilianRescueKnowledge=NS(RescueObjectivePhase=lambda _: pressure_phase),
                   MissionPlanner=NS(HasActiveMissionDeadline=lambda: deadline,
                                     HasBleedingSquadmate=lambda _: False, ShouldEvacuate=lambda _: False))
        section = CONTROLLER.split("// A single stationary support order", 1)[1]
        section = bindings(section[section.index("    if (bHavePlan"):section.index("    // One extra native long query")])
        section = section.replace("bContactReactionSelected = ChooseRevealedContactReaction(",
            "bContactReactionSelected, RemainingContactLOS, AmbushUnit, AmbushAction, AmbushTargetIndex, ReadyContactSupport, ContactArmCost, ContactArmValue = ChooseRevealedContactReaction(")
        section = re.sub(r'(QueueRoutineOverwatchMarker\("revealed_contact_preparation",)\s+(.*?)\);',
                         lambda match: match[1] + uc_concat(match[2].replace("@", '$ " " $')) + ");", section, flags=re.S)
        case = """
BestUnit = Scout; BestPath = UCArray([1, 7]); BestScore = 80.0; BestAction = none;
BestMovePlanner = "mission"; bHavePlan = true; bMove = true; bArea = false;
bContactSnapshotComplete = true; bPreContactChoice = false; bSquadOverwatchSafe = true;
bCombatThreats = false; bPatrolActive = false; bAnyReadyObjective = false; bSquadUrgentHealAvailable = false;
bContactReactionSelected = false; BestLocations = UCArray(); FocusHistoryIndex = 97; FocusBattle = none;
bSelectedRoute = true; bSelectedPatrolMove = false; bSelectedPatrolReaction = false;
AmbushUnit = none; AmbushAction = none; AmbushTargetIndex = -1; ReadyContactSupport = 0; ContactArmCost = 0; ContactArmValue = 0;
"""
        tail = "\nreturn (bMove,BestUnit,BestAction,BestScore,bContactReactionSelected,RemainingContactLOS);"
        run = ROUTES.compile_fragment("Select",
            "Scout,BestMissionContactEvidence,ContactSnapshotUnits,bRevealedContactPrepared,RemainingContactLOS,PatrolAmbushPlanner",
            case + section + tail, env)
        detail = f"status=1 reason=revealed_native_geometry_los pairs_left=22 opening_slot={slot} route_source=Local"
        return run(self.scout, detail, UCArray([NS(ObjectID=41), NS(ObjectID=42)]),
                   spent, los, NS(HasActiveStaging=lambda: False))

    def test_squad_covers_contact_then_same_turn_retains_scout_move(self):
        """Four soldiers yield three candidate partners, with one rifle order before movement."""
        move, unit, arm, score, prepared, remaining = self.decide()
        self.assertFalse(move)
        self.assertTrue(prepared)
        self.assertIs(self.sniper, unit)
        self.assertEqual((24, 5.0, 36), (arm.AbilityObjectRef.ObjectID, score, remaining))
        self.assertEqual((True, self.scout, None, 80.0, False, 40), self.decide(spent=True))
        self.assertTrue(all(call.args[0] != self.scout.ObjectID for call in self.ray.call_args_list))

    def test_blocked_sniper_and_weapon_or_ap_limits_change_the_order(self):
        """A blocked rifle lane grants no support and a one-AP sniper can only arm a pistol."""
        self.hidden.add(self.sniper.ObjectID)
        self.assertIs(self.ranger, self.decide()[1])
        self.hidden.add(self.grenadier.ObjectID)
        self.assertTrue(self.decide()[0])
        self.hidden.clear()
        self.sniper.points = 1
        self.assertIs(self.ranger, self.decide()[1])
        self.out_of_range.add(self.ranger.ObjectID)
        self.assertIs(self.grenadier, self.decide()[1])

    def test_pressure_or_unknown_snapshot_slot_keeps_move(self):
        """Deadlines, rescue, missing contact or exhausted checks keep the winning legal move."""
        for flags in ({'deadline': True}, {'pressure_phase': 1}, {'pressure_phase': -1},
                      {'los': 0}, {'slot': 0}, {'slot': 3}, {'spent': True}):
            with self.subTest(flags=flags):
                self.assertTrue(self.decide(**flags)[0])
        self.ray.assert_not_called()

    def test_route_records_first_contact_slot_and_resets_it_on_unknown(self):
        """A mid-route positive ray carries the matching snapshot slot."""
        route = ROUTES.RoutineContactBudgetTests()
        route.setUp()
        unit = route.fixture.soldier()
        tiles = UCArray([0, 400, 800, 2000])
        inputs = (unit, tiles, route.fixture.refs, UCArray(), True, "snapshot", 0, 100, 8, 8, "", True)
        status, _, _, _, reason, slot = route.assess_with_slot(*inputs)
        self.assertEqual((1, "revealed_native_geometry_los", 1), (status, reason, slot))
        route.fixture.unknown_los = True
        self.assertEqual(0, route.assess_with_slot(*inputs, 4)[-1])

    def test_successful_native_order_spends_the_opening_once(self):
        """Keep the one-order gate behind the common native success check."""
        body = function_body(CONTROLLER, "MakeDecision")
        after_submit = body.index("if (bContactReactionSelected || (bMove")
        self.assertLess(body.index("StopWithStatus(\"Engine rejected planned action\""), after_submit)
        self.assertIn("bRevealedContactPrepared = true;", body[after_submit:after_submit + 250])
        self.assertIn("bRevealedContactPrepared = false;", body)
