"""Test the shared approach segment with the same map, group and reaction adapters as direct LOS."""
import os
from pathlib import Path
import re
from types import SimpleNamespace as NS
import unittest

from test_environment_choice_v103 import Vector
from test_melee_additional_contact import CONTACT, ContactFixture, Tile, UnitFixture, UCArray
from test_routine_contact_budget_v55 import compile_fragment
from test_ui_gating import function_body


class SharedApproach(unittest.TestCase):
    """Two active squad members, an inactive enemy group and a legal blue step."""

    def setUp(self):
        """Use consistent SDK distances and current actor identities throughout one frame."""
        self.start, self.end = Tile(21, 17, 1), Tile(27, 19, 1)
        self.s = UnitFixture(1, "Grenadier")
        self.friend = UnitFixture(2, "Specialist")
        self.friend.TileLocation = Tile(19, 24, 1)
        self.friend.IsConcealed = lambda: False
        self.friend.UnitSize = 1
        self.fx = ContactFixture(self.s, UnitFixture(10, "Target", 9, "Alien"), [self.start, self.end])
        self.fx.target.UnitSize = 1
        self.fx.target.TileLocation = Tile(49, 25, 1)
        self.fx.target.GetCurrentStat = lambda _: 12
        self.fx.detector.TileLocation = Tile(48, 25, 1)
        self.fx.detector.GetCurrentStat = lambda _: 12
        self.fx.history.roster = [self.s, self.friend]
        self.s.GetAssociatedPlayerID = lambda: 5
        self.friend.FindAbility = lambda _: NS(ObjectID=54)
        self.s.GetVisibilityRadius = self.friend.GetVisibilityRadius = lambda: 27
        self.partner_shot = self.fx.objects[54] = self.make_shot(2)
        self.shot = self.make_shot(1)
        self.seen = {}
        self.world = NS(IsTileOutOfRange=lambda _: False,
            GetPositionFromTileCoordinates=lambda t: Vector(t.X, t.Y, t.Z) * 96,
            GetTileCoordinatesFromPosition=lambda p: Tile(round(p.X / 96), round(p.Y / 96), round(p.Z / 96)),
            CanSeeTileToTile=self.ray)
        self.ready = True
        self.offered = False
        self.zone = NS(Origin=Vector(0, 0, 0), SideA=Vector(0, 0, 0), SideB=Vector(0, 0, 0))
        self.battle = NS(bKismetDisabledInterceptMovement=True, MapData=NS(ObjectiveLocation=Vector(1200, 800, 96)))
        self.fx.history.GetSingleGameStateObjectForClass = lambda _: self.battle
        self.spawn = NS(GetCurrentXComLocation=lambda: Vector(100, 100, 0),
                        BuildEncounterZone=lambda *_: self.zone, CastVector=lambda v: Vector(v.X, v.Y, 0))
        for group in self.fx.groups.values():
            group.GetUnitMidpoint = lambda epoch: (epoch == 37, Tile(48, 25, 1))
            group.GetNearestEnemyLocation = lambda center: (True, Vector(2304, 2016, 96))
            group.DESTINATION_REACHED_SIZE_SQ = 192 ** 2
            group.bInterceptObjectiveLocation = False
            group.TurnCountForLastDestination = 0
            group.MAX_TURNS_BETWEEN_DESTINATIONS = 2
            group.CurrentTargetLocation = Vector(0, 0, 0)
            group.MyEncounterZoneDepth = group.MyEncounterZoneWidth = 100
            group.MyEncounterZoneOffsetFromLOP = group.MyEncounterZoneOffsetAlongLOP = 0
            group.MyEncounterZoneVolumeTag = 'test'
        self.fx.history.ai = [NS(m_iPlayerObjectID=9, StatsData=NS(TurnCount=11))]
        self.fx.detector.GetAssociatedPlayerID = self.fx.target.GetAssociatedPlayerID = lambda: 9
        self.uc = self.bind()

    @staticmethod
    def make_shot(owner):
        """One installed rifle reaction with a sight-limited native range."""
        return NS(OwnerStateObject=NS(ObjectID=owner), GetValidWeaponRange=lambda: (0, 0),
                  GetMyTemplate=lambda: NS(AbilityTargetStyle=NS(Class="single")))

    def ray(self, source, target):
        """Track the sample shared across all three rays and simulate native distance."""
        self.seen.setdefault(source, []).append(target)
        pos = self.world.GetPositionFromTileCoordinates
        return True, NS(DefaultTargetDist=(pos(source) - pos(target)).norm2())

    def bind(self):
        """Adapt out values, iterator syntax and SDK classes while retaining every policy gate."""
        squad = NS(IsLocalSoldier=lambda actor, owner: owner == 5,
                   HasReadyOpeningOverwatch=lambda actor: self.ready, HasAffordableOpeningReaction=lambda *_: True,
                   FindOverwatch=lambda *_: (self.offered, NS(AbilityObjectRef=NS(ObjectID=54))),
                   HasAmbushShotAmmo=lambda *args: True)
        env = dict(vars(self.fx.uc), Squad=squad, XWORLD=self.world, eStat_Mobility=1, Max=max,
                   Combat=NS(ResolveStockReactionShot=lambda _, shot: shot,
                             IsReclaimableControlledSquadmate=lambda *_: False),
                   XComGameState_Ability=lambda a: a, FMin=min, FMax=max, Normal=lambda v: v * (1/v.norm2()**0.5),
                   SPAWNMGR=self.spawn, XComGameState_BattleData=lambda obj: obj, VSizeSq=lambda v: v.norm2(),
                   Vector=Vector, VSize=lambda v: v.norm2()**0.5, FiniteWaypointCoordinate=lambda n: abs(n) <= 1e8,
                   METERSTOUNITS=lambda meters: meters * 64)
        source = CONTACT.read_text()
        for name, args in (

            ("PartnerReaction", "Partner"), ("SharedSight", "Soldier,Shot"),
            ("SharedRay", "Position,Sample,Sight"),
            ("AddCandidatePoint", "Candidate,Center,ReachedSq,Choices"),
            ("HasRecentDestination", "Group,OwnerID,Visited=0"),
            ("PatrolCandidates", "Group,HistoryIndex,OwnerID,Choices"),
            ("ProjectApproach", "Origin,Toward,Advance"),
            ("LanePartners", "Soldier,Supports,Ranges"),
            ("SupportOnSample", "Supports,Ranges,Sample,RemainingLOS"),
            ("BuildApproachSamples", "EnemyTile,Destination,Advance,Choices,Samples"),
            ("SharedSegment", "Origin,Destination,Supports,Ranges,Samples,Sight,RemainingLOS,Detail=''"),
            ("CompareSharedApproach", "Soldier,Shot,Destination,HistoryIndex,KnownUnits,RemainingDetectors,RemainingLOS,Evidence=''"),
        ):
            body = function_body(source, name)
            for original, replacement in (
                ("class'APX_SquadPlanner'.static.", "Squad."), ("class'APX_CombatPlanner'.static.", "Combat."),
                ("class'APX_FullIntel'.default.", "FullIntel."), ("class'X2AbilityTarget_Single'", '"single"'),
                ("foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Member)", "foreach XCOMHISTORY.roster(Member)"),
                ("if (!Squad.FindOverwatch(Partner, Arm, Slot, PointCost))", "Ok, Arm = Squad.FindOverwatch(Partner); if (!Ok)"),
                ("Shot.GetValidWeaponRange(MinRange, MaxRange);", "MinRange, MaxRange = Shot.GetValidWeaponRange();"),
                ("return `XWORLD.CanSeeTileToTile(Position, Sample, Visibility)",
                 "Seen, Visibility = XWORLD.CanSeeTileToTile(Position, Sample); return Seen"),
                ("foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_AIPlayerData', Data)", "foreach XCOMHISTORY.ai(Data)"),
                ("class'APX_PatrolKnowledge'.static.", ""), ("class'XComGameState_BattleData'", "0"),
                ("class'XComWorldData'.const.WORLD_StepSize", "96"),
                ("for (Index = 0; Index < Supports.Length; ++Index)", "for Index in range(Supports.Length)"),
                ("if (!Group.GetNearestEnemyLocation(Center, Intercept))",
                 "Found, Intercept = Group.GetNearestEnemyLocation(Center); if (!Found)"),
                ("!Group.GetUnitMidpoint(Midpoint, HistoryIndex)", "!HasCenter"),
                ("if (Spawn == none", "HasCenter, Midpoint = Group.GetUnitMidpoint(HistoryIndex); if (Spawn == none"),
                ("local array<TTile> Choices, Samples, Supports;",
                 "Choices=UCArray(); Samples=UCArray(); Supports=UCArray();"),
                ("local vector StartPoint, Direction, Side, EndPoint;", "Side=Vector(0,0,0);"),
                ("Participants = SupportOnSample", "Participants, RemainingLOS = SupportOnSample"),
                ("Choice = SharedSegment(", "Choice, RemainingLOS, Detail = SharedSegment("),
                ("Evidence $=", "Evidence = Evidence $")):
                body = body.replace(original, replacement)
            if name == "SupportOnSample":
                body = re.sub(r"return ([^;]+);", r"return (\1, RemainingLOS);", body)
            if name == "SharedSegment":
                body = "SharedNow=0; SharedAfter=0; AloneNow=0; AloneAfter=0;" + body
                body = re.sub(r"return ([^;]+);", r"return (\1, RemainingLOS, Detail);", body)
            if name == "CompareSharedApproach":
                body = "Preference=0; Detail='';" + body
                body = re.sub(r"Evidence = Evidence (.*?);", r"CurrentContactEvidence = Evidence \1; Evidence = CurrentContactEvidence;", body)
                body = re.sub(r"return ([^;]+);", r"return (\1, RemainingLOS, Evidence);", body)
            env[name] = compile_fragment(name, args, body, env)
        return NS(**env)

    def compare(self, rays=24):
        """Evaluate both current and projected friendly lines on the same enemy segment."""
        return self.uc.CompareSharedApproach(self.s, self.shot, self.end, 37, self.fx.known, 4, rays)

    def test_isolated_advance_then_overlapping_alternative(self):
        """Holding is preferable in isolation. A closer supporter makes the same advance useful."""
        result, remaining, detail = self.compare()
        self.assertEqual((-1, 0), (result, remaining))
        self.assertIn("alone_after=", detail)
        self.assertEqual(self.seen[self.start], self.seen[self.end])
        self.assertEqual(self.seen[self.start], self.seen[self.friend.TileLocation])
        self.friend.TileLocation = Tile(28, 22, 1)
        self.fx.known.pop(0)
        self.assertEqual(1, self.compare()[0])
        self.assertEqual((0, 11, ""), self.compare(11))

    def test_reaction_and_partner_identity(self):
        """Missing or ambiguous support cannot qualify, including an unaffordable reaction."""
        self.assertTrue(self.uc.LanePartners(self.s, UCArray(), UCArray()))
        self.assertIs(self.uc.PartnerReaction(self.friend), self.partner_shot)
        self.ready = False
        self.assertIsNone(self.uc.PartnerReaction(self.friend))
        self.assertIn("unavailable_reaction", self.compare()[2])
        self.offered = True
        self.assertIs(self.uc.PartnerReaction(self.friend), self.partner_shot)
        self.assertEqual(0, self.uc.SharedSight(self.s, self.partner_shot))
        self.assertEqual(1728, self.uc.SharedSight(self.s, self.shot))
        self.fx.history.roster.append(self.friend)
        self.assertFalse(self.uc.LanePartners(self.s, UCArray(), UCArray()))

    def test_boundary_and_unknown_segment(self):
        """The range boundary is inclusive. A short ray budget never certifies coverage."""
        self.assertTrue(self.uc.SharedRay(self.start, Tile(39, 17, 1), 1728))
        self.assertFalse(self.uc.SharedRay(self.start, Tile(40, 17, 1), 1728))
        self.assertEqual((0, 11, ""), self.uc.SharedSegment(
            self.start, self.end, UCArray([self.friend.TileLocation]), UCArray([1728]),
            UCArray([self.end] * 4), 1728, 11))

    def test_shared_pair_yields_to_full_coverage(self):
        """Two equally numerous sample sets differ in how many shooters can hit the same point."""
        close, far = Tile(1,0,1), Tile(12,0,1)
        for n in range(2, 6):
            positions = UCArray([Tile(6,0,1)] + [Tile(12,i,1) for i in range(1,n)])
            radii = UCArray([650] + [501] * (n - 1))
            self.assertEqual((n, 0), self.uc.SupportOnSample(positions, radii, far, n))
            for a,b,winner in ((close,far,1), (far,close,-1)):
                value, left, detail = self.uc.SharedSegment(a,b,positions,radii,UCArray([a,b]),100,2*(2+n))
                self.assertEqual((value,left), (winner,0))
                self.assertIn(("shooters_after=" if winner == 1 else "shooters_now=") + str(n+1), detail)

    def test_current_stored_aim_depends_on_ai_owner_and_age(self):
        """Preserve a recent stored point and reject a stale or unrelated player clock."""
        group = self.fx.groups[42]
        group.TurnCountForLastDestination = 10
        group.CurrentTargetLocation = Vector(28, 19, 1) * 96
        self.assertTrue(self.uc.HasRecentDestination(group, 9))
        self.assertFalse(self.uc.HasRecentDestination(group, 3))
        points = UCArray()
        self.uc.PatrolCandidates(group, 37, 9, points)
        self.assertEqual([Tile(28, 19, 1)], points)
        group.TurnCountForLastDestination = 7
        group.MAX_TURNS_BETWEEN_DESTINATIONS = 4
        self.assertTrue(self.uc.HasRecentDestination(group, 9))
        group.MAX_TURNS_BETWEEN_DESTINATIONS = 2
        self.uc.PatrolCandidates(group, 37, 9, points)
        self.assertEqual([], points)

    def test_allowed_corners_objective_and_intercept_are_independent(self):
        """Rotate an encounter zone and remove the already reached corner before projection."""
        group = self.fx.groups[42]
        points = UCArray()
        self.zone = NS(Origin=Vector(48, 25, 0) * 96, SideA=Vector(0, 7, 0) * 96,
                       SideB=Vector(-5, 0, 0) * 96)
        self.assertEqual('possible_zone', self.uc.PatrolCandidates(group, 37, 9, points))
        self.assertEqual([Tile(48, 32, 1), Tile(43, 32, 1), Tile(43, 25, 1)], points)
        self.assertFalse(self.uc.AddCandidatePoint(Vector(43, 25, 1) * 96, Vector(0, 0, 0), 0, points))
        self.assertFalse(self.uc.AddCandidatePoint(Vector(float('nan'), 0, 0), Vector(0, 0, 0), 0, points))
        self.battle.bKismetDisabledInterceptMovement = False
        self.uc.PatrolCandidates(group, 37, 9, points)
        self.assertEqual(Tile(24, 21, 1), points[0])
        self.assertEqual(4, len(points))
        group.bInterceptObjectiveLocation = True
        self.battle.MapData.ObjectiveLocation = Vector(13, 30, 2) * 96
        self.assertEqual('objective_possible', self.uc.PatrolCandidates(group, 37, 9, points))
        self.assertEqual([Tile(24, 21, 1), Tile(13, 30, 2)], points)
        self.assertEqual('missing_group', self.uc.PatrolCandidates(group, 38, 9, points))
        self.assertFalse(points)

    def test_live_zone_reaches_position_comparison_without_partial_credit(self):
        """A populated encounter needs more rays. A short budget must keep the original action."""
        self.fx.known.pop(0)
        self.zone = NS(Origin=Vector(48, 25, 0) * 96, SideA=Vector(0, 7, 0) * 96,
                       SideB=Vector(-5, 0, 0) * 96)
        choice, _, detail = self.compare(12)
        self.assertEqual(choice, 0)
        self.assertIn("shared_gate=ray_budget", detail)
        self.assertFalse(self.seen)
        choice, _, detail = self.compare(50)
        self.assertIn("model=possible_zone directions=3", detail)
        self.assertIn(Tile(48, 32, 1), self.seen[self.start])
        self.assertEqual(-1, choice)

    def test_projection_and_support_match_the_same_tile(self):
        """Saturate movement at the destination and preserve an alternate side route."""
        start = Vector(0, 0, 0)
        self.assertEqual(Tile(2, 0, 0), self.uc.ProjectApproach(start, Tile(2, 0, 0), 384))
        self.assertEqual(Tile(4, 0, 0), self.uc.ProjectApproach(start, Tile(8, 0, 0), 384))
        samples = UCArray()
        self.uc.BuildApproachSamples(Tile(0, 0, 0), Tile(10, 0, 0), 384,
                                     UCArray([Tile(0, 9, 0), Tile(8, 0, 0)]), samples)
        self.assertEqual(5, len(samples))
        self.assertIn(Tile(0, 4, 0), samples)
        covered, left = self.uc.SupportOnSample(UCArray([Tile(70, 0, 0), Tile(1, 0, 0)]),
                                                 UCArray([1728, 500]), Tile(0, 4, 0), 2)
        self.assertEqual((True, 0), (covered, left))

    def test_changed_map_rotations_and_larger_squads(self):
        """Rotate and translate the whole fight. Vary squad size and active supporter position."""
        self.fx.known.pop(0)
        for dx, dy, angle in ((0, 0, 0), (11, 14, 1), (23, 8, 2), (60, 30, 3)):
            def tile(x, y):
                """Rotate about the map center and translate the resulting tile."""
                for _ in range(angle):
                    x, y = 52-y, x
                return Tile(x+dx, y+dy, 2)

            self.s.TileLocation, self.end = tile(21, 17), tile(27, 19)
            self.friend.TileLocation = tile(19, 24)
            self.fx.detector.TileLocation = tile(48, 25)
            self.fx.history.roster = [self.s, self.friend]
            self.assertEqual(-1, self.compare(90)[0])
            for identity in range(3, 7):
                ally = UnitFixture(identity, 'Soldier')
                ally.TileLocation = tile(28, 22) if identity == 3 else tile(18, 19 + identity)
                ally.IsConcealed = lambda: False
                ally.UnitSize = 1
                ally.GetVisibilityRadius = lambda: 27
                self.fx.objects[100 + identity] = self.make_shot(identity)
                ally.FindAbility = lambda _, key=100 + identity: NS(ObjectID=key)
                self.fx.history.roster.append(ally)
                self.assertEqual(1, self.compare(90)[0])
            self.fx.history.roster.reverse()
            self.assertEqual(1, self.compare(90)[0])

    @unittest.skipUnless(os.environ.get('APX_SDK_SOURCE_ROOT'), 'private WOTC SDK unavailable')
    def test_sdk_zone_construction_and_passive_boundary(self):
        """Check SDK geometry sources and reject calls that update AI, choose a goal or draw RNG."""
        sdk = Path(os.environ['APX_SDK_SOURCE_ROOT']) / 'XComGame/Classes'
        group = (sdk / 'XComGameState_AIGroup.uc').read_text(encoding='utf-8-sig')
        intercept = function_body(group, 'ShouldMoveToIntercept')
        self.assertIn('SpawnManager.BuildEncounterZone(', intercept)
        self.assertIn('EncounterCorners[3]', intercept)
        self.assertIn('SYNC_RAND_STATIC', intercept)
        self.assertIn('UpdateCurrentLineOfPlay', function_body(group, 'XComSquadMidpointPassedGroup'))
        code = CONTACT.read_text()
        for unsafe in ('XComSquadMidpointPassedGroup(', 'ShouldMoveToIntercept(', 'SYNC_RAND',
                       'UpdateCurrentLineOfPlay(', 'ModifyStateObject(', 'SubmitGameState('):
            self.assertNotIn(unsafe, code)
