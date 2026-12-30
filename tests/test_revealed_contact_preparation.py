"""Exercise the selected contact route, stock reaction preview and controller ordering."""

import re
from itertools import permutations
from types import FunctionType, SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

import test_routine_contact_budget_v55 as ROUTES
import test_routine_overwatch_evidence as recording
import test_contact_choice_v139 as orders
from test_mission_log import LOG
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
        unit = NS(ObjectID=identity, bRemoved=False, UnitSize=1, TileLocation=identity, points=points,
                  GetReference=lambda: identity, GetAssociatedPlayerID=lambda: 915,
                  IsAbleToAct=lambda: True, IsConcealed=lambda: False, IsEnemyUnit=lambda _: True,
                  NumAllReserveActionPoints=lambda: 0, GetVisibilityRadius=lambda: 250)
        unit.NumActionPoints = lambda: unit.points
        return unit

    def add_reaction(self, unit, identifier, name, damage, cost):
        """Expose a legal self-targeted arm action and its owned weapon's reaction."""
        weapon = NS(BaseDamage=NS(Damage=damage))
        style = NS(ValidatePrimaryTargetOptionFromRemoteLocation=lambda *_: True)
        shot = NS(loaded=True, SourceWeapon=NS(ObjectID=identifier+100), bRemoved=False, GetSourceWeapon=lambda: NS(GetMyTemplate=lambda: weapon),
                  GetMyTemplate=lambda: NS(AbilityTargetStyle=style, AbilityCosts=UCArray()),
                  GetValidWeaponRange=lambda *_: (0, 250))
        arm = NS(ObjectID=identifier, bRemoved=False, SourceWeapon=shot.SourceWeapon, OwnerStateObject=unit, GetMyTemplateName=lambda: name, reaction=shot,
                 GetMyTemplate=lambda: NS(AbilityCosts=UCArray([NS(GetPointCost=lambda *_: cost)])))
        action = NS(AvailableCode="AA_Success", bInputTriggered=True, bFreeAim=False,
                    AbilityObjectRef=NS(ObjectID=identifier), AvailableTargets=UCArray([NS(PrimaryTarget=unit, AdditionalTargets=UCArray())]))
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
        cache.UnitObjectRef = soldier
        cache.LastUpdateHistoryIndex = 97
        cache.AvailableActions = UCArray(action for action in self.native_actions.get(identity, [])
            if self.actors[action.AbilityObjectRef.ObjectID].GetMyTemplate().AbilityCosts[0].GetPointCost() <= soldier.points)
        return True

    @staticmethod
    def empty_arm():
        """Initialize the native defaults of a planner-owned ContactArm."""
        return NS(Soldier=None, Action=NS(AbilityObjectRef=NS(ObjectID=0)), Value=0.0, WeaponID=0,
                  PointCost=0, Slot=-1)

    def bind_readers(self):
        """Translate native out parameters and share the real controller frame gates."""
        env = self.environment
        self.world = NS(Pauser=None)
        self.frame = object()
        self.history.GetGameStateFromHistory = lambda _: self.frame
        rules = env["TACTICALRULES"]
        rules.GetCachedUnitActionPlayerRef = lambda: NS(ObjectID=915)
        rules.GetLocalClientPlayerObjectID = lambda: 915
        env.update(PreparedScout=1, PreparedObserver=42, PreparedOwner=915,
                   WorldInfo=self.world, DetonationCaptureHistory=self.history,
                   DetonationCaptureFrame=self.frame, bEnabled=True, string=str, EmptyArm=self.empty_arm)
        for name, args in (("IsCurrentAidDecision", "HistoryIndex"), ("CurrentFireDecision", "HistoryIndex,PlayerID"),
                           ("RevealedOpeningSlot", "Evidence")):
            env[name] = ROUTES.compile_fragment(name, args, function_body(CONTROLLER, name), env)
        env['self'] = NS(**env)
        body = bindings(function_body(CONTROLLER, "ChooseRevealedContactReaction"))
        body = "Scanned = 0;" + body
        body = body.replace("foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Soldier)",
                            "Roster = XCOMHISTORY.Roster(); foreach Roster(Soldier)")
        body = body.replace("if (++Scanned > 96", "Scanned += 1; if (Scanned > 96")
        body = body.replace("return false;", "return (false, RemainingLOS);")
        env["ChooseRevealedContactReaction"] = ROUTES.compile_fragment("ChooseRevealedContactReaction",
            "Opener,ContactUnits,ContactSlot,HistoryIndex,RemainingLOS,Opening,bRevealedContactPrepared", body, env)
        self.planner_code = {}
        for name in ("NoteContact", "PartnerBlock", "ContactArmBlock", "CollectContactPartner",
                     "CompareContactArms", "CheckContactLane", "GetContactOrder", "DescribeContact", "FindOverwatch",
                     "ReadAmbushVisibility", "AmbushRangeBlock", "ContactOfferVeto", "IncompleteContactRoster"):
            args = re.search(r"function (?:\w+ )?" + name + r"\(([^)]*)\)", SQUAD).group(1)
            params = ",".join(p.split()[-1] + ("=0" if name == "NoteContact" and 'optional' in p else "")
                              for p in args.split(",") if p.strip())
            self.planner_code[name] = ROUTES.compile_fragment(name, params, self.adapt(name), env)

    @staticmethod
    def adapt(name):
        """Expose the actual planner branches, adapting only UE3 locals, strings and output references."""
        body = bindings(function_body(SQUAD, name))
        body = body.replace("foreach Ability.GetMyTemplate().AbilityCosts(Cost)",
                            "Costs = Ability.GetMyTemplate().AbilityCosts; foreach Costs(Cost)")
        body = body.replace("local GameRulesCache_Unit Cache;", "Cache=NS(); bSawArm=false; Value=0;")
        body = body.replace("local GameRulesCache_VisibilityInfo Visibility;", "Visibility=NS();")
        body = body.replace("local float MinRange, MaxRange;", "MinRange=0; MaxRange=0;")
        body = body.replace("local ContactArm Entry, Existing;", "Entry=EmptyArm(); Rank=0;")
        body = body.replace("local int BestID;", "BestID=0;")
        body = body.replace("Shot.GetValidWeaponRange(", "MinRange, MaxRange = Shot.GetValidWeaponRange(")
        body = re.sub(r"\)\.\s+ValidatePrimaryTargetOptionFromRemoteLocation",
                      ").ValidatePrimaryTargetOptionFromRemoteLocation", body)
        body = body.replace("Block = Opening.ContactArmBlock(", "Block, Value = Opening.ContactArmBlock(")
        body = body.replace("Reason = CheckContactLane(", "Reason, RemainingLOS = CheckContactLane(")
        body = body.replace("Status = ReadAmbushVisibility(", "Status, RemainingLOS = ReadAmbushVisibility(")
        body = re.sub(r"if \(!FindOverwatch\((.*?)\)\)",
                      r"Found, Entry.Action, Entry.Slot, Entry.PointCost, Entry.Value, Entry.WeaponID = FindOverwatch(\1); if (!Found)", body)
        body = re.sub(r"ContactNotes.AddItem\((.*?)\);", lambda m: "ContactNotes.AddItem("+uc_concat(m[1])+");", body)
        outputs = dict(FindOverwatch="Action,TargetIndex,PointCost,ReactionValue,WeaponID",
                       ContactArmBlock="Value", CheckContactLane="RemainingLOS",
                       ReadAmbushVisibility="RemainingLOS", CompareContactArms="RemainingLOS")
        if name in outputs:
            body = re.sub(r"return ([^;]+);", r"return (\1," + outputs[name] + ");", body)
        if name == "GetContactOrder":
            body += "return (Soldier,Action,Slot,Value);"
        return "global ContactDropped, ContactUsed, ContactSkipped, ContactUnknown, FirstReady, ContactReady, ContactGate;" + body

    def new_planner(self):
        """Instantiate a fresh set of fields and methods for this single order."""
        planner = NS(**self.environment)
        env = vars(planner)
        env.update(self=planner, ContactEnemy=0, ContactPartners=UCArray(), ContactArms=ROUTES.RouteCandidateArray(),
                   ContactNotes=UCArray(), ContactDropped=0, ContactSkipped=0, ContactReady=0, ContactUsed=0,
                   ContactUnknown=0, FirstReady=self.empty_arm(), Join=lambda *xs: ''.join(map(str, xs)))
        for name, code in self.planner_code.items():
            env[name] = FunctionType(code.__code__, env, argdefs=code.__defaults__)
        self.planner = planner
        return planner

    def decide(self, deadline=False, spent=False, pressure_phase=0, los=40, slot=2, recorder=True):
        """Run the production post-planning comparison and return the dispatched kind."""
        if recorder is True:
            recorder = NS(QueueRoutineOverwatchMarker=Mock())
        env = dict(self.environment, CanUseMove=lambda *_: True, MissionRecorder=recorder, NewPlanner=self.new_planner,
                   RoutineOverwatch=NS(ExcludeFromStreak=Mock()),
                   CivilianRescueKnowledge=NS(RescueObjectivePhase=lambda _: pressure_phase),
                   MissionPlanner=NS(HasActiveMissionDeadline=lambda: deadline,
                                     HasBleedingSquadmate=lambda _: False, ShouldEvacuate=lambda _: False))
        section = CONTROLLER.split("// A single stationary support order", 1)[1]
        section = bindings(section[section.index("    if (bHavePlan"):section.index("    // First compare a different scout")])
        section = section.replace("new(self) class'APX_SquadPlanner'", "NewPlanner()")
        section = section.replace("bContactReactionSelected = ChooseRevealedContactReaction(",
                                  "bContactReactionSelected, RemainingContactLOS = ChooseRevealedContactReaction(")
        section = section.replace("RemainingContactLOS, ContactOpening);", "RemainingContactLOS, ContactOpening,bRevealedContactPrepared);")
        section = section.replace("ContactOpening.GetContactOrder(",
            "AmbushUnit, AmbushAction, AmbushTargetIndex, ContactArmValue = ContactOpening.GetContactOrder(")
        case = """
BestUnit = Scout; BestPath = UCArray([1, NS(X=7,Y=8,Z=9)]); BestScore = 80.0; BestAction = none;
BestMovePlanner = "mission"; bHavePlan = true; bMove = true; bArea = false;
bContactSnapshotComplete = true; bPreContactChoice = false; bSquadOverwatchSafe = true;
bCombatThreats = false; bPatrolActive = false; bAnyReadyObjective = false; bSquadUrgentHealAvailable = false;
bContactReactionSelected = false; BestLocations = UCArray(); FocusHistoryIndex = 97; FocusBattle = none;
bSelectedRoute = true; bSelectedPatrolMove = false; bSelectedPatrolReaction = false;
AmbushUnit = none; AmbushAction = none; AmbushTargetIndex = -1; ContactArmValue = 0;
"""
        tail = "\nreturn (bMove,BestUnit,BestAction,BestScore,bContactReactionSelected,RemainingContactLOS);"
        run = ROUTES.compile_fragment("Select",
            "Scout,BestMissionContactEvidence,ContactSnapshotUnits,bRevealedContactPrepared,RemainingContactLOS,PatrolAmbushPlanner",
            case + section + tail, env)
        detail = f"status=1 reason=revealed_native_geometry_los pairs_left=22 opening_slot={slot} route_source=Local"
        return run(self.scout, detail, UCArray([NS(ObjectID=41), NS(ObjectID=42)]),
                   spent, los, NS(HasActiveStaging=lambda: False))

    def test_spent_order_belongs_to_one_scout_observer_and_owner(self):
        """Reopen evaluation only for a different comparison. Existing action gates still run."""
        env = self.environment["ChooseRevealedContactReaction"].__globals__
        for key in ("PreparedScout", "PreparedObserver", "PreparedOwner"):
            with self.subTest(field=key), patch.dict(env, {key: 99}):
                self.assertTrue(self.decide(spent=True)[4])
        self.assertFalse(self.decide(spent=True)[4])

    def test_squad_covers_contact_then_same_turn_retains_scout_move(self):
        """Four soldiers yield three candidate partners, with one rifle order before movement."""
        move, unit, arm, score, prepared, remaining = self.decide()
        self.assertFalse(move)
        self.assertTrue(prepared)
        self.assertIs(self.sniper, unit)
        self.assertEqual((24, 5.0, 37), (arm.AbilityObjectRef.ObjectID, score, remaining))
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

    def test_partial_budget_roster_and_weapon_permutations(self):
        """One cache per unique partner, one ray per location and no credit for unseen lanes."""
        for units in permutations(self.soldiers[1:]):
            self.history.Roster = lambda: (self.enemy, self.scout, *units, self.sniper)
            for _ in range(2):
                self.native_actions[4].reverse()
                for budget in (1, 2, 3):
                    self.cache.reset_mock()
                    self.ray.reset_mock()
                    move, unit, action, _, prepared, remaining = self.decide(los=budget)
                    self.assertEqual((budget == 1, budget >= 2, 0), (move, prepared, remaining))
                    self.assertEqual((1, 0) if move else (4, 24),
                                     (unit.ObjectID, action.AbilityObjectRef.ObjectID if action else 0))
                    self.assertCountEqual([2, 3, 4], [c.args[0] for c in self.cache.call_args_list])
                    self.assertEqual([4, 2, 3][:budget], [c.args[0] for c in self.ray.call_args_list])
                    self.assertEqual((budget, 3 - budget), (self.planner.ContactReady, self.planner.ContactSkipped))

    def test_ties_and_per_weapon_fallback(self):
        """Break ties by IDs and retain a cheaper legal pistol if the primary fails a native condition."""
        self.add_reaction(self.sniper, 21, "Overwatch", 5, 1)
        self.add_reaction(self.ranger, 26, "Overwatch", 5, 1)
        self.history.Roster = lambda: self.soldiers[::-1]
        for _ in range(2):
            for actions in self.native_actions.values():
                actions.reverse()
            self.assertEqual(26, self.decide(los=2)[2].AbilityObjectRef.ObjectID)
            self.assertEqual(21, self.planner.ContactArms[1].Action.AbilityObjectRef.ObjectID)
        self.actors[21].reaction.loaded = False
        self.actors[24].reaction.GetValidWeaponRange = lambda *_: (10, 5)
        self.decide()
        self.assertIn("4,21,121,ammo", self.planner.ContactNotes)
        self.assertIn("4,24,124,range", self.planner.ContactNotes)
        self.assertIn("4,25,125,ready", self.planner.ContactNotes)
        self.assertEqual(3, self.planner.ContactReady)

    def test_distinct_reasons_for_missing_support(self):
        """Price only legal arms and preserve the first supported reason for each failed offer."""
        self.history.Roster = lambda: (self.scout, self.ranger, self.enemy)
        arm = self.actors[22]
        row = self.native_actions[2][0]
        self.assertEqual("below_two", self.review()['gate'])
        with patch.dict(self.native_actions, {2: UCArray()}):
            self.assertEqual('no_offer', self.review()['probes'][0]['reason'])
        for obj, key, value, reason in (
                (self.ranger, 'bRemoved', True, 'stale_unit'),
                (self.ranger, 'IsConcealed', lambda: True, 'unavailable'),
                (self.ranger, 'points', 0, 'ap'),
                (self.ranger, 'NumAllReserveActionPoints', lambda: 1, 'reserved'),
                (self, 'unsafe', {2}, 'hazard'),
                (self.environment['TACTICALRULES'], 'GetGameRulesCache_Unit', lambda *_: False, 'cache'),
                (row, 'bFreeAim', True, 'offer'),
                (arm, 'OwnerStateObject', self.enemy, 'offer'),
                (row, 'AvailableCode', 'AA_CannotAfford_ActionPoints', 'cost'),
                (row, 'AvailableCode', 'AA_CannotAfford_AmmoCost', 'ammo'),
                (row, 'AvailableCode', 'AA_CannotAfford_Charges', 'charges'),
                (self.environment['CombatPlanner'], 'FindSelfTarget', lambda *_: -1, 'self_target'),
                (self.environment['self'], 'CanUseAction', lambda *_: False, 'repeat'),
                (arm, 'reaction', None, 'weapon'),
                (arm.reaction, 'GetMyTemplate', lambda: NS(AbilityCosts=UCArray([1]*17)), 'cost_limit'),
                (arm.reaction, 'loaded', False, 'ammo'),
                (arm.reaction.GetMyTemplate().AbilityTargetStyle, 'ValidatePrimaryTargetOptionFromRemoteLocation',
                 lambda *_: False, 'target'),
                (self, 'out_of_range', {2}, 'range')):
            with self.subTest(reason=reason):
                with patch.object(obj, key, value):
                    review = self.review()
                self.assertEqual(('no_offer', reason, 0), (review['gate'], review['probes'][0]['reason'], review['used']))

    def review(self, **args):
        """Decode the one real deferred marker without inventing a native receipt."""
        recorder = Mock()
        self.decide(recorder=recorder, **args)
        recorder.QueueRoutineOverwatchMarker.assert_called_once()
        kind, detail = recorder.QueueRoutineOverwatchMarker.call_args.args
        self.assertEqual('revealed_contact_preparation', kind)
        row = LOG.EVIDENCE.opening_support([dict(seq=3, details=detail)], 97, 2, 915, {})
        self.assertIsNotNone(row, detail)
        return row

    def test_missing_and_exhausted_are_not_negative_rays(self):
        """Omitted soldiers may have a lane. A hidden or unknown top arm never confirms a second lane."""
        self.hidden.add(4)
        partial = self.review(los=2)
        self.assertEqual(('budget', 1, 1, 2), (partial['gate'], partial['support_lanes'], partial['skipped'], partial['best']))
        self.assertEqual('two_lanes', self.review(los=3)['gate'])
        self.ray.side_effect = lambda *_: False
        unknown = self.review()
        self.assertEqual(('unknown', 3, 3), (unknown['gate'], unknown['unknown'], unknown['used']))
        with patch.object(self.environment['TACTICALRULES'], 'VisibilityMgr', None):
            absent = self.review()
            self.assertEqual(('unknown', 3, 0), (absent['gate'], absent['unknown'], absent['used']))
        self.assertEqual('budget', self.review(los=0)['gate'])
        self.assertEqual('spent', self.review(spent=True)['gate'])
        self.assertEqual('contact', self.review(slot=3)['gate'])
        self.enemy.bRemoved = True
        self.assertEqual('contact', self.review()['gate'])
        self.enemy.bRemoved = False
        self.history.Roster = lambda: (self.enemy, self.scout)
        self.assertEqual('no_partners', self.review()['gate'])

    def test_record_and_roster_limits(self):
        """Fail closed on stale offers and roster overflow. Bound both diagnostics and reads."""
        self.history.Roster = lambda: (*self.soldiers, *([self.enemy] * 93))
        self.assertEqual('roster_limit', self.review()['gate'])
        self.ray.assert_not_called()
        self.history.Roster = lambda: self.soldiers
        with patch.dict(self.native_actions, {2: self.native_actions[2] * 81}):
            self.assertEqual('offer_limit', self.review()['probes'][0]['reason'])
        def stale(identity, cache):
            """Expose a complete cache from an earlier decision."""
            self.read_cache(identity, cache)
            cache.LastUpdateHistoryIndex -= 1
            return True
        with patch.object(self.environment['TACTICALRULES'], 'GetGameRulesCache_Unit', stale):
            self.assertEqual(['cache'] * 3, [p['reason'] for p in self.review()['probes']])
        for identity in range(5, 16):
            soldier = self.soldier(identity, 2)
            self.soldiers += (soldier,)
            self.actors[identity] = soldier
            self.add_reaction(soldier, identity+50, 'Overwatch', 1, 1)
        review = self.review()
        self.assertEqual((12, 12, 2, 2), (review['used'], len(review['probes']), review['skipped'], review['dropped']))

    def dispatch(self, selection, submit, recorder=None, rejected=None):
        """Pass the real selected arm through cache, frame, native call and one-order consumption."""
        move, unit, action, score, prepared, _ = selection
        self.assertTrue(prepared and not move)
        env = self.environment
        approach = orders.comparison(NS(NumRebuilds=3), XCOMHISTORY=self.history,
                                     TACTICALRULES=env['TACTICALRULES'], Squad=env['SquadPlanner'])
        main = orders.MAIN
        check = main.index("if (bCheckApproach && (!Approach.CurrentMap()", main.index("bSuccess = PC.GameStateMoveUnitSingle"))
        final = main[check:main.index("if (FireOrder != none", check)]
        start = main.index("SubmittedContext = class'XComGameStateContext_Ability'")
        send = main[start:main.index("if (bCaptureRoutineArm)", start)].replace(
            "class'XComGameStateContext_Ability'.static.", "Native.")
        start = main.index("if (MissionRecorder != none)\n    {\n        if (bMove)\n            MissionRecorder.ChosenMove(")
        reply = main[start:main.index('if (bMove && bPreContactChoice)', start)]
        frame = dict(env, PullView=None, Approach=approach, BestUnit=unit, BestAction=action,
                     BestScore=score, BestTargetIndex=0, BestPath=UCArray(), BestLocations=UCArray(),
                     PlayerRef=NS(ObjectID=915), FocusHistoryIndex=97, bMove=move, bArea=False,
                     bContactReactionSelected=prepared, AmbushOutcome='', bCoordinateOpening=False,
                     CivilianMargin=-1, ContactOpening=self.planner, FireOrder=None,
                     bGrappling=False,bPreparingRun=False,
                     MissionRecorder=recorder, DecisionInterval=.1, Native=NS(ActivateAbility_ReturnContext=submit),
                     StopWithStatus=Mock(), StatusNoPlan=9, StatusRejected=10, RejectedContactFrame=rejected,
                     bRevealedContactPrepared=False)
        run = ROUTES.compile_fragment("Arm", "", "global RejectedContactFrame,bRevealedContactPrepared;"
                                     + orders.validation() + final + send + reply, frame)
        run()
        return NS(**run.__globals__)

    def test_one_replan_and_late_guards(self):
        """A missing offer gets one replan. OFF, pause, history and player changes cannot submit."""
        selected = self.decide()
        submit = Mock()
        rules = self.environment['TACTICALRULES']
        for obj, key, value in ((self.world, 'Pauser', 1), (self, 'frame', object()),
                                (rules, 'GetLocalClientPlayerObjectID', lambda: 5),
                                (rules, 'GetCachedUnitActionPlayerRef', lambda: NS(ObjectID=500)),
                                (self.history, 'GetCurrentHistoryIndex', lambda: 98)):
            with patch.object(obj, key, value):
                self.assertIsNone(self.dispatch(selected, submit).RejectedContactFrame)
                self.assertEqual('changed', self.review()['gate'])
        with patch.dict(self.environment['IsCurrentAidDecision'].__globals__, bEnabled=False):
            self.assertIsNone(self.dispatch(selected, submit).RejectedContactFrame)
        with patch.dict(self.native_actions, {4: UCArray()}):
            first = self.dispatch(selected, submit)
            self.assertIs(self.frame, first.RejectedContactFrame)
            first.StopWithStatus.assert_not_called()
            self.dispatch(selected, submit, rejected=first.RejectedContactFrame).StopWithStatus.assert_called_once()
            self.assertIs(self.ranger, self.decide()[1])
        submit.assert_not_called()

    def attempt(self, enabled, accepted):
        """Record one decision and a controlled engine reply before flushing the real optional marker."""
        budget = recording.RecorderBudgetTests()
        budget.setUp()
        logs, state = budget.install_recorder(100)
        recorder = budget.recorder if enabled else None
        state['Emit']('start', '|player=915|revision=mission-report-v161')
        state['Emit']('decision', '|turn=1|history=97')
        self.ray.reset_mock()
        self.cache.reset_mock()
        selection = self.decide(los=2, recorder=recorder)
        state['PreparedChoiceFields'] = ('|kind=action|unit=4|target=4|ability=SniperRifleOverwatch'
                                         '|ability_id=24|turn=1|history_before=97')
        submit = Mock(return_value=object() if accepted else None)
        frame = self.dispatch(selection, submit, recorder)
        submit.assert_called_once_with(self.native_actions[4][0], 0, [])
        self.assertEqual((accepted, int(not accepted)), (frame.bRevealedContactPrepared, frame.StopWithStatus.call_count))
        self.assertEqual((2, 4), (self.ray.call_count, self.cache.call_count))
        self.assertEqual(3 if enabled else 2, len(logs))
        budget.recorder.FlushRoutineOverwatchMarkers()
        self.assertEqual(4 if enabled else 2, len(logs))
        return '\n'.join(logs), frame.bRevealedContactPrepared

    @staticmethod
    def reports(text):
        """Read the same recorded decision through both JSON and human report paths."""
        report = LOG.analyze_logs([('Launch.log', text)])
        row, = report['sessions'][0]['decision_evidence']['decisions']
        return row, LOG.human_summary(report)

    def test_native_response_and_recording_parity(self):
        """Only success spends preparation. After a stop a fresh decision reads the changed situation."""
        for enabled in (False, True):
            for accepted in (False, True):
                text, spent = self.attempt(enabled, accepted)
                row, summary = self.reports(text)
                if enabled:
                    state = 'accepted_no_result' if accepted else 'rejected'
                    self.assertEqual(state, row['status'])
                    view = row['opening_support']
                    self.assertEqual((True, 4, 24, 124, 80., 5., 1), (view['matches_order'], view['best'], view['arm'],
                        view['weapon'], view['route_score'], view['nominal_damage_per_ap'], view['skipped']))
                    self.assertIn(f"gate=two_lanes choice=overwatch response={state}", summary)
                    self.assertIn("3/23/123=budget", summary)
                else:
                    self.assertNotIn('opening_support', row)
                with patch.object(self.sniper, 'points', 1):
                    self.assertIs(self.scout if accepted else self.ranger, self.decide(spent=spent)[1])

    def test_partial_legacy_and_conflicting_evidence(self):
        """Never borrow a receipt, reconstruct a missing marker or certify duplicate lanes."""
        text, _ = self.attempt(True, True)
        for before, after in (('v161', 'v160'), ('owner=915', 'owner=8'), ('history=97 owner=', 'history=96 owner='),
                              ('history_before=97', 'history_before=96'), ('gate=two_lanes', 'gate=budget'),
                              ('ready probe=2', 'ready probe=4'), ('probe=3,23,123,budget', ''),
                              ('support_lanes=2', 'support_lanes=1'), ('arm_ap=2', 'arm_ap=NaN'),
                              ('prepared=True', 'prepared=False'), ('budget=2', 'budget=2 budget=2')):
            self.assertIn(before, text)
            row, _ = self.reports(text.replace(before, after))
            self.assertNotIn('opening_support', row, after)
        start, decision, chosen, marker = text.splitlines()
        for changed, expected in (('', 'missing'), (chosen.replace('ability_id=24', 'ability_id=25'), 'unmatched')):
            row, summary = self.reports('\n'.join([start, decision, changed, marker]))
            self.assertIn('response=' + expected, summary)
            self.assertIs(row['opening_support']['matches_order'], False if changed else None)
        detail = marker.split('details=')[1].split('|')[0]
        observation = dict(seq=4, details=detail)
        for records in ([observation, observation], [dict(observation, seq=2)], [dict(observation, details='x'*2049)]):
            self.assertIsNone(LOG.EVIDENCE.opening_support(records, 97, 2, 915, {}))

    def test_move_requires_same_destination(self):
        """A later sweep proposal for this scout cannot take credit for the initial route."""
        budget = recording.RecorderBudgetTests()
        budget.setUp()
        logs, state = budget.install_recorder(100)
        state['Emit']('start', '|player=915|revision=mission-report-v161')
        state['Emit']('decision', '|turn=1|history=97')
        self.assertTrue(self.decide(los=1, recorder=budget.recorder)[0])
        budget.recorder.FlushRoutineOverwatchMarkers()
        state['Emit']('chosen', '|kind=move|unit=1|x=7|y=8|z=9|move_planner=mission|accepted=True|history_before=97')
        text = '\n'.join(logs)
        for actual, expected in ((text, True), (text.replace('x=7', 'x=6'), False)):
            row, summary = self.reports(actual)
            self.assertIs(row['opening_support']['matches_order'], expected)
            self.assertIn('gate=budget choice=route response=' + ('accepted_no_result' if expected else 'unmatched'),
                          summary)
