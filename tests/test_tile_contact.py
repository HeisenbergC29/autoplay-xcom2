"""Run v193 contact fields and movement competition with native SDK answers supplied by doubles."""
import re
from types import SimpleNamespace as NS
import unittest

import test_shared_approach as shared
import test_routine_contact_budget_v55 as routes
from test_melee_additional_contact import CONTACT, Tile, UCArray
from test_routine_contact_budget_v55 import compile_fragment
from test_ui_gating import function_body


def bind_fields(geometry, rules):
    """Reuse the actual v192 patrol projection and group checks. Adapt UC instance data and native out values."""
    source = CONTACT.read_text()
    state = NS(SupportTiles=UCArray(), DetectedGroups=UCArray(), RoadContacts=UCArray(), ExposedRoute=UCArray(), Fields=UCArray(), Observers=UCArray(), LosingConcealment=UCArray(),
               ExposedMembers=UCArray(), AdditionalGroups=UCArray(), FixedGroups=UCArray(), SampleGroups=UCArray())
    env = dict(vars(geometry.uc), Chain=NS(Exposure=lambda *_:0), State=state, TACTICALRULES=rules, eTeam_XCom=1, CT_None=0,
               Sqrt=__import__("math").sqrt, Square=lambda v:v*v, Abs=abs, FClamp=lambda x,a,b:max(a,min(x,b)), Min=min, Max=max, Len=len, CellDefaults=lambda: NS(EntryGroup=0, bForecast=False, RevealGroups=UCArray(), PossibleGroups=UCArray()),
               ObserverDefaults=lambda: NS(Directions=UCArray(), Detection=0, bObservedHeading=False,
                                           bRecentGoal=False, ContinuedHeading=None),
               FrozenTile=Tile, TileCopy=NS, VSize=lambda p: (p.X**2 + p.Y**2 + p.Z**2)**0.5, StartTile=lambda u: getattr(u, "TurnStartLocation", u.TileLocation))
    properties = "FieldMover FieldWorld FieldHistory FieldFrame FieldRebuilds bFieldIncomplete Observers Fields ForecastRays RoadBand RoadGroup LandingBand LandingGroup"
    properties += " AfterRevealCount bOpeningView IntendedGroup LosingConcealment ExposedMembers AdditionalGroups RevealWitnesses bUncertainReveal"
    properties += " FieldViewer FieldReason RoadViewer LandingViewer LandingReason"
    properties += " SupportTiles DetectedGroups RoadContacts ExposedRoute bRouteIncomplete FixedGroups SampleGroups bCompareTeam bMoreFronts TeamCount"
    for name, args in (
        ("ContinueHeading", "Start,Origin,Allowance,Future"), ("FieldIsCurrent", ""), ("AddFieldObserver", "UnitID"),
        ("BeginFields", "Soldier,KnownUnits,bComplete,HistoryIndex,bForOpening=False"),
        ("EntryWitness", "Tile,RevealGroups"), ("ApproachWitness", "Observer,Goal,Tile"),
        ("ForecastWitness", "Tile"), ("AddFronts", "Sources,UnionGroups"),
        ("BeginTeamComparison", ""), ("ExtendsFronts", "Cell"), ("ReadField", "Tile,bLanding"),
        ("IncludeStep", "Cell"), ("MultipleEntry", ""), ("Separation", "Tile"), ("TeamEntryValue","Score,Path"), ("RouteBand", "Path"), ("PlanningBand", "Path"), ("RankField", "Band,Value,Threshold,ChargedStatus"),
        ("DescribeFields", "Path"), ("SetOpeningTarget", "Enemy"), ("ObserveReveal", "Member,Outcome"),
        ("NeedsRevealMove", "UnitID"), ("SafeAfterOpening", "UnitID,Tile"), ("DescribeReveal", ""),
    ):
        body = function_body(source, name)
        if name == "ContinueHeading":
            body = body.replace("Future = Origin;", "Future = TileCopy(X=Origin.X,Y=Origin.Y,Z=Origin.Z);")
            body = body.replace("return false;", "return (False,None);").replace(
                "return !FieldWorld.IsTileOutOfRange(Future);", "return (!FieldWorld.IsTileOutOfRange(Future), FrozenTile(Future.X,Future.Y,Future.Z));")
        for old, new in (
                ("Observer.bObservedHeading = ContinueHeading", "Observer.bObservedHeading,Observer.ContinuedHeading = ContinueHeading"),
                ("class'APX_FullIntel'.default.", "FullIntel."),
                ("foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Member)", "foreach XCOMHISTORY.roster(Member)"),
                ("class'APX_SquadPlanner'.static.", "Squad."),
                ("class'APX_ChainRisk'.static.", "Chain."),
                ("local int Count, SavedRays;", "Count = 0; SightGroups = UCArray();"),
                ("Cell.EntryGroups = DetectedGroups;", "Cell.EntryGroups = UCArray(DetectedGroups);"),
                ("Combined = FixedGroups;", "Combined = UCArray(FixedGroups);"),
                ("Fields[Index].PossibleGroups = SampleGroups;", "Fields[Index].PossibleGroups = UCArray(SampleGroups);"),
                ("class'XComGameState_Unit'", "'unit'"),
                ("local int Index, Result;", "Result = 0;"),
                ("local int Segment, Result;", "Result = 0; Angle = 0;"),
                ("local int Result, Exposure;", "Result = 0;"),
                ("local ContactObserver Observer;", "Observer = ObserverDefaults();"),
                ("Enemy.TurnStartLocation", "StartTile(Enemy)"),
                ("local ContactField Cell;", "Cell = CellDefaults();"),
                ("foreach Fields[Index].RevealGroups(GroupID)", "Groups = Fields[Index].RevealGroups; foreach Groups(GroupID)"),
                ('RevealWitnesses $= " exposed=" $ Member.ObjectID $ ":" $ GroupID;',
                 'Detail = " exposed=" $ Member.ObjectID $ ":" $ GroupID; RevealWitnesses += Detail;'),
                ("for (Segment = 1; Segment <= 2; ++Segment)", "for Segment in (1, 2)"),
                ("for (Step = 1; Step < Path.Length - 1; ++Step)", "for Step in range(1, Path.Length - 1)"),
                ("if (!FieldWorld.CanSeeTileToTile(Sample, Tile, Info))",
                 "Visible, Info = FieldWorld.CanSeeTileToTile(Sample, Tile); if (!Visible)")):
            body = body.replace(old, new)
        body = re.sub(r"\b(" + "|".join(properties.split()) + r")\b", r"State.\1", body)
        env[name] = compile_fragment(name, args, body, env)
    return NS(**env)


class FieldCases(unittest.TestCase):
    """Use one unengaged patrol and a second group that already fights the player."""

    def setUp(self):
        """One movable patrol has a recent goal. The soldier is one step from an exposed stop."""
        geometry = self.geometry = shared.SharedApproach()
        geometry.setUp()
        self.s = geometry.s
        self.s.GetTeam = lambda: 1
        self.s.CanTakeCover = lambda: True
        self.s.GetCurrentStat = lambda _: 6
        self.s.GetMaxStat = lambda _: 6
        self.s.GetMyTemplate = lambda: NS(bCanTakeCover=False)
        self.s.NumActionPoints = lambda: 2
        self.start = geometry.start
        self.end = Tile(22, 17, 1)
        self.safe = Tile(21, 16, 1)
        self.fx = geometry.fx
        self.enemy = self.fx.detector
        self.fx.target.GetVisibilityRadius = lambda: 5
        self.enemy.TileLocation = Tile(28, 17, 1)
        self.enemy.GetVisibilityRadius = lambda: 3
        self.enemy.GetCurrentStat = lambda _: 6
        self.fx.groups[41].IsEngaged = lambda: True
        self.fx.groups[42].IsEngaged = lambda: False
        self.fx.groups[42].GetUnitMidpoint = lambda _: (True, self.enemy.TileLocation)
        self.world = geometry.world
        self.world.NumRebuilds = 0
        self.world.GetCoverTypeForTarget = lambda *_: 0
        self.goal(Tile(17, 17, 1))
        self.viewers = {}
        self.reads = []
        self.rules = NS(GetLocalClientPlayerObjectID=lambda: 5, VisibilityMgr=NS(GetAllViewersOfLocation=self.view))
        self.map = bind_fields(geometry, self.rules)
        self.begin()

    def goal(self, tile):
        """Publish an eligible recent destination in actual world units."""
        group = self.fx.groups[42]
        group.TurnCountForLastDestination = 10
        group.CurrentTargetLocation = self.world.GetPositionFromTileCoordinates(tile)

    def view(self, tile, output, kind, frame):
        """A viewer list is distinct from a ray and keyed by the full XYZ tile."""
        self.assertEqual((kind, frame), ("unit", 37))
        self.reads.append(tile)
        output.extend(self.viewers.get(tile, []))

    def observe(self, tile, enemy=25, distance=100, basic=True):
        """Set the stock basic-sight flag independently of straight-line geometry."""
        self.viewers.setdefault(tile, []).append(NS(SourceID=enemy, bVisibleBasic=basic,
                                                     DefaultTargetDist=distance ** 2))

    def begin(self, complete=True):
        """Discard the last mover's history and cached results."""
        self.map.BeginFields(self.s, self.fx.known, complete, 37)

    def route(self, *steps):
        """Evaluate only steps after the occupied start."""
        return self.map.RouteBand(UCArray([self.start, *steps]))

    def test_squad_union_and_approach(self):
        """A second independent patrol matters even with no AP on the far flank."""
        for ids in ((41, 42, 42), (42, 41), (42, 42)):
            combined = UCArray()
            self.map.AddFronts(UCArray(ids), combined)
            self.assertEqual(len(set(ids)), len(combined))
        self.fx.groups[41].IsEngaged = lambda: False
        self.observe(self.geometry.friend.TileLocation, self.fx.target.ObjectID)
        self.begin()
        self.map.BeginTeamComparison()
        self.assertIn(41, self.map.State.FixedGroups)
        self.assertFalse(self.map.ExtendsFronts(NS(EndGroup=41, PossibleGroups=[], RevealGroups=[41])))
        path = UCArray([self.start, self.end])
        self.assertEqual(1, self.map.PlanningBand(path))
        self.assertTrue(self.map.State.bMoreFronts)
        self.assertAlmostEqual(4.8, self.map.RankField(1,12,4,0))
        self.assertIn("team_fronts=2", self.map.DescribeFields(path))
        self.begin()
        self.assertFalse(self.map.State.FixedGroups)

    def test_projected_turn_and_height(self):
        """Only one of two possible stops intersects a sampled patrol direction."""
        self.assertTrue(self.map.FieldIsCurrent())
        predicted = self.map.DescribeFields(UCArray([self.start, self.end]))
        self.assertIn("landing_viewer=25", predicted)
        self.assertIn("forecast=sample_with_recent_goal", predicted)
        self.assertEqual([42], [o.GroupID for o in self.map.State.Observers])
        observer = self.map.State.Observers[0]
        self.assertEqual(1, self.map.ApproachWitness(observer, observer.Directions[0], self.end))
        self.assertEqual(42, self.map.ForecastWitness(self.end))
        self.assertEqual(1, self.route(self.end))
        self.assertEqual(0, self.route(self.safe))
        self.assertEqual(0, self.route(Tile(22, 17, 2)))
        self.goal(Tile(35, 18, 1))
        self.begin()
        self.assertEqual(0, self.route(self.end))

    def test_observed_heading_without_recent_goal(self):
        """Use only the last bounded displacement. Reject floor jumps, pauses and implausible speeds."""
        self.fx.groups[42].TurnCountForLastDestination = 0
        self.enemy.TurnStartLocation = Tile(32, 17, 1)
        self.begin()
        observer = self.map.State.Observers[0]
        self.assertTrue(observer.bObservedHeading)
        self.assertEqual(24, observer.ContinuedHeading.X)
        self.assertEqual(1, self.route(self.end))
        self.assertIn("observed_displacement", self.map.DescribeFields(UCArray([self.start, self.end])))
        for start in (Tile(28, 17, 1), Tile(29, 17, 2), Tile(9, 17, 1)):
            self.assertFalse(self.map.ContinueHeading(start, self.enemy.TileLocation, observer.Advance, None)[0])

    def test_group_contact_is_not_mutual_sight(self):
        """An engaged group is irrelevant. Basic visibility of a new observer beats forecasts."""
        self.observe(self.end, enemy=10)
        self.observe(self.end, basic=False)
        self.assertEqual(0, self.map.EntryWitness(self.end, UCArray()))
        self.assertEqual(1, self.route(self.end))
        self.observe(self.end)
        self.fx.known.reverse()
        self.begin()
        self.assertEqual(42, self.map.EntryWitness(self.end, UCArray()))
        self.assertEqual(2, self.route(self.end))
        self.fx.groups[42].IsEngaged = lambda: True
        self.begin()
        self.assertEqual(0, self.route(self.end))

    def test_civilian_is_not_an_incomplete_combat_group(self):
        """A neutral observer remains in the original concealment roster without disabling patrol ranking."""
        self.fx.target.IsCivilian = lambda: True
        self.fx.target.GroupMembershipID = 0
        self.begin()
        self.assertEqual(2, len(self.fx.known))
        self.assertEqual(0, self.route(self.safe))
        self.assertEqual(1, self.route(self.end))

    def test_concealed_mover_and_stationary_cover(self):
        """Entering detection ignores cover. A moving observer must flank a hidden stationary unit."""
        self.s.IsConcealed.return_value = True
        self.s.GetConcealmentDetectionDistance.return_value = 192
        self.world.GetCoverTypeForTarget = lambda *_: 1
        self.observe(self.end, distance=193)
        self.begin()
        self.assertEqual(0, self.route(self.end))
        self.world.GetCoverTypeForTarget = lambda *_: 0
        self.begin()
        self.assertEqual(1, self.route(self.end))
        self.observe(self.end, distance=192)
        self.world.GetCoverTypeForTarget = lambda *_: 1
        self.begin()
        self.assertEqual(2, self.route(self.end))
        self.s.UnitBreaksConcealment.return_value = False
        self.begin()
        self.assertEqual(0, self.route(self.end))

    def test_crossing_cache_and_witness(self):
        """Reuse only the current sight read when a crossing becomes a destination."""
        self.assertEqual(0, self.route(self.end, self.safe))
        self.assertEqual(1, self.route(self.end))
        self.assertEqual(1, self.reads.count(self.end))
        self.observe(self.end)
        self.begin()
        self.assertEqual(2, self.route(self.end, self.safe))
        detail = self.map.DescribeFields(UCArray([self.start, self.end, self.safe]))
        self.assertIn("crossing=2 crossing_group=42 landing=0 landing_group=0", detail)
        self.assertIn("tile=21,16,1 band=2", detail)
        self.assertIn("crossing_viewer=25 landing_viewer=0", detail)
        self.assertIn("direction=observer_to_tile", detail)
        self.assertEqual(2, self.reads.count(self.end))

    def test_missing_data_budgets_and_freshness(self):
        """No goal, no frame, missing observer, unsupported footprint or exhaustion cannot certify green."""
        self.fx.groups[42].TurnCountForLastDestination = 0
        self.begin()
        self.assertEqual(-1, self.route(self.end))
        self.assertIn("forecast=missing_direction", self.map.DescribeFields(UCArray([self.start, self.end])))
        self.assertEqual(0, self.route(Tile(1, 1, 1)))
        self.begin(False)
        self.assertEqual(-1, self.route(self.safe))
        self.goal(Tile(15, 17, 1))
        self.begin()
        self.map.State.ForecastRays = 96
        self.assertEqual(-1, self.route(self.end))
        self.map.AddFieldObserver(777)
        self.assertEqual(-1, self.route(self.safe))
        self.observe(self.start)
        self.assertEqual(-1, self.map.RouteBand(UCArray([self.safe, self.end])))
        self.enemy.UnitSize = 2
        self.begin()
        self.assertEqual(-1, self.route(self.safe))
        self.enemy.UnitSize = 1
        self.begin()
        for i in range(48):
            self.assertEqual(i, self.map.ReadField(Tile(i, 2, 1), False))
        self.assertEqual(-1, self.route(self.safe))
        self.world.NumRebuilds += 1
        self.assertEqual(-1, self.route(Tile(1, 2, 1)))
        self.begin()
        self.fx.index += 1
        self.assertFalse(self.map.FieldIsCurrent())
        self.fx.index -= 1
        self.rules.GetLocalClientPlayerObjectID = lambda: 6
        self.assertEqual(-1, self.route(self.end))

    def test_rank_is_soft_and_never_charges_twice(self):
        """Monotonic ranks preserve the threshold and existing penalties."""
        rank = self.map.RankField
        self.assertEqual([6, 8.8, 10.4, 12], [rank(band, 12, 4, 0) for band in [2, 1, -1, 0]])
        for band in (2, 1, -1, 0):
            self.assertEqual(3, rank(band, 3, 4, 0))
            self.assertEqual(12, rank(band, 12, 4, 1))
        self.assertEqual(12, rank(-1, 12, 4, -1))

    def competition(self, prefix, candidates, **options):
        """Combine actual prefix, local sampling, hazard and controller comparison with the same mover and detectors."""
        selection = routes.RoutineContactBudgetTests()
        selection.setUp()
        selection.fixture.refs = self.fx.known
        selection.assess_with_slot.__globals__.update(XWORLD=self.world, XCOMHISTORY=self.fx.history,
            VSizeSq=lambda vector: vector.norm2(), METERSTOUNITS=lambda meters: 64 * meters)
        chosen = selection.choose_route(self.s, prefix, candidates, [1024, 128, 512], [],
                                        tile_map=self.map, **options)
        found, path, score, routine, ticket = chosen
        if not found:
            return []
        proposal = NS(unit=self.s, found=found, path=path, score=score, routine=routine, ticket=ticket)
        winner, result, _, _ = selection.controller_selection([proposal])
        self.assertIs(winner, self.s)
        return result

    def test_prefix_reconsidered_unless_urgent(self):
        """A patrol approaching the usual prefix creates a choice. Hazard and timer still win."""
        prefix, alternative = [self.start, self.end], [self.start, self.safe]
        self.assertEqual(alternative, self.competition(prefix, [alternative]))
        self.assertEqual(prefix, self.competition(prefix, [alternative], hazards=[self.safe]))
        self.assertEqual(prefix, self.competition(prefix, [alternative], deadline=True))
        self.assertEqual([], self.competition(prefix, [], second=True))

    def test_combat_comparison_before_controller_selection(self):
        """The lower raw score may win before squad selection. The only possible route remains usable."""
        first, next_path = [self.start, self.end], [self.start, self.safe]
        kwargs = dict(gains={self.end: 16, self.safe: 13}, immediate_threats=True, prioritize=False)
        for candidates in ([first, next_path], [next_path, first]):
            self.assertEqual(next_path, self.competition([], candidates, **kwargs))
        self.assertEqual(first, self.competition([], [first], **kwargs))
        self.observe(self.end)
        self.begin()
        self.assertEqual(next_path, self.competition([], [first, next_path], **kwargs))
        self.assertEqual(first, self.competition([], [first, next_path], rejected=[self.safe], **kwargs))

    def test_lost_snapshot_and_out_of_budget(self):
        """Never consume the optional second move on incomplete forecasts."""
        self.begin(False)
        prefix = [self.start, self.end]
        self.assertEqual([], self.competition(prefix, [[self.start, self.safe]], second=True))
        self.assertEqual(prefix, self.competition(prefix, []))


    def test_two_visible_groups_only_after_reveal(self):
        """Normal sight of two groups is conditional caution outside both detection radii."""
        self.fx.groups[41].IsEngaged = lambda: False
        self.fx.target.GetCurrentStat = lambda _: 0
        self.fx.target.DoesUnitBreaksConcealmentIgnoringDistance = lambda: False
        self.enemy.GetCurrentStat = lambda _: 0
        self.s.IsConcealed.return_value = True
        self.observe(self.end, distance=165)
        self.observe(self.end, enemy=10, distance=175)
        self.observe(self.end, enemy=10, distance=175)
        self.begin()
        path = UCArray([self.start, self.end])
        self.assertEqual(0, self.map.RouteBand(path))
        self.assertEqual(1, self.map.PlanningBand(path))
        self.assertIn("ordinary_sight_groups=2", self.map.DescribeFields(path))
        self.s.IsConcealed.return_value = False
        self.begin()
        self.assertEqual(2, self.map.PlanningBand(path))


class ExposureOpening(unittest.TestCase):
    """Run the actual controller, ambush preparation and field checks together."""

    def setUp(self):
        """Bind both native fixtures to the same history frame and real group identities."""
        import test_ambush_readiness as ambush

        f = self.f = ambush.AmbushFixture()
        geo = self.geo = shared.SharedApproach()
        geo.setUp()
        geo.world.NumRebuilds = 0
        fx = geo.fx
        fx.index = 18
        fx.groups[41].IsEngaged = fx.groups[42].IsEngaged = lambda: False
        fx.groups[41].m_arrMembers[0].ObjectID = f.enemy.ObjectID
        fx.objects.update(f.objects)
        f.enemy.GroupMembershipID = 41
        f.enemy.bRemoved = False
        f.enemy.DoesUnitBreaksConcealmentIgnoringDistance = lambda: False
        f.enemy.GetCurrentStat = lambda _: 9
        f.opener.IsEnemyUnit = lambda other: other.ObjectID in (25, 90)
        f.opener.UnitBreaksConcealment = lambda _: True
        f.opener.GetConcealmentDetectionDistance = lambda _: 100
        f.opener_ability.MayBreakConcealmentOnActivation = lambda target: target == 90
        f.rules.GetLocalClientPlayerObjectID = lambda: 1
        self.danger = {2}
        f.rules.VisibilityMgr.GetAllViewersOfLocation = self.view
        geo.uc.XComGameState_Unit = lambda value: value
        geo.uc.XWORLD = geo.world
        geo.uc.eTeam_XCom = 1
        f.environment.update(APX_FullIntel_default=fx.full_intel, ContactSnapshotUnits=UCArray(
            [ambush.reference(90), ambush.reference(25)]), XWORLD=geo.world, NewFields=self.new_map)
        f.ability(f.rear, "StandardShot", [90])
        f.ability(f.ally, "StandardShot", [90])

    def new_map(self):
        """Capture the same cache used by the production selector."""
        self.grid = bind_fields(self.geo, self.f.rules)
        return self.grid

    def view(self, tile, output, kind, frame):
        """The intended group sees everybody. Only specified tiles expose an extra patrol."""
        self.assertEqual((kind, frame), ("unit", 18))
        output.append(NS(SourceID=90, bVisibleBasic=True, DefaultTargetDist=200**2))
        if getattr(tile, 'UnitID', tile.Key) in self.danger:
            output.append(NS(SourceID=25, bVisibleBasic=True, DefaultTargetDist=200**2))

    def test_wingman_first_then_opener(self):
        """Keep the opener ready, spend one blue action on a safer shot lane, then read the updated positions."""
        f = self.f
        unit, _, _, path, count, detail = f.select()
        self.assertIs(unit, f.rear)
        self.assertEqual((path[-1].Key, count), ("destination", 1))
        self.assertIn("avoid_reveal:2", detail)
        self.assertIn("primary_group=41 losing=3 other_groups=1 exposed_units=1", f.markers[0][1])
        self.assertTrue(self.grid.NeedsRevealMove(2))
        self.assertFalse(self.grid.SafeAfterOpening(2, f.rear.TileLocation))
        f.rear.TileLocation = path[-1]
        f.rear.ap = 1
        self.assertIs(f.select(preparations=1)[1], f.opening)
        self.assertIn("other_groups=0", self.grid.DescribeReveal())

    def test_retain_for_others_but_not_for_shooter(self):
        """A protection effect saves an ally, but cannot exempt the acting shooter from its own break."""
        f = self.f
        f.concealment_effect(f.rear, retains=True)
        self.assertIs(f.select()[1], f.opening)
        self.assertIn("losing=2 other_groups=0", self.grid.DescribeReveal())
        self.danger = {1, 2}
        f.concealment_effect(f.opener, retains=True)
        self.assertIn("avoid_reveal:1", f.select()[-1])
        self.assertIn("exposed=1:42", self.grid.DescribeReveal())
        self.assertFalse(self.grid.NeedsRevealMove(2))

    def test_same_group_seen_twice_and_no_points(self):
        """An exposed participant with no AP is still counted, but cannot be ordered to move."""
        self.danger = {2, 3}
        f = self.f
        f.rear.ap = f.ally.ap = 0
        self.assertIs(f.select()[1], f.opening)
        self.assertIn("other_groups=1 exposed_units=2", self.grid.DescribeReveal())
        self.assertEqual([], f.builds)

    def test_no_guarantee_no_extra_order(self):
        """Native retention, danger on arrival, urgency, safety veto and stale turn keep the original attack."""
        f = self.f
        self.danger.add("destination")
        self.assertIs(f.select()[1], f.opening)
        self.assertEqual([], f.builds)
        self.danger = {2}
        f.deadline = True
        self.assertIs(f.select()[1], f.opening)
        f.deadline = False
        f.unsafe = True
        self.assertIs(f.select()[1], f.opening)
        f.unsafe = False
        self.assertIs(f.select(preparations=6)[1], f.opening)
        self.assertIs(f.select(complete=False)[1], f.opening)
        self.assertIn("partial=True", self.grid.DescribeReveal())
        f.opener_ability.MayBreakConcealmentOnActivation = lambda _: False
        f.markers.clear()
        self.assertIs(f.select()[1], f.opening)
        self.assertNotIn("squad_reveal", [kind for kind, _ in f.markers])
        self.assertIsNone(f.squad.ReviewReveal(f.opener, f.opening, 0, UCArray(), True, 17))
