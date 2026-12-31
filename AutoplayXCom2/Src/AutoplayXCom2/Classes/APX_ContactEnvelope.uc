// Current-state contact envelope for native, already-known tactical actors.
// -1 UNKNOWN; 0 CLEAR at the explicitly declared CURRENT movement horizon;
//  1 CAUTION (real known source of possible detection/fire).
// The separate per-actor contact fields project patrol directions. They never
// certify a future route, alter visibility, advance AI navigation or draw RNG.
class APX_ContactEnvelope extends Object config(AutoplayXCom2)
    dependson(X2GameRulesetVisibilityDataStructures, XGTacticalGameCoreNativeBase, X2GameRuleset, XComAISpawnManager);

var config int MaxGroups;
var config int MaxMembers;
// Snapshot cardinality is distinct from the number of detector/tile checks.
var config int MaxDetectors;
var config int MaxRoutineDetectorChecks;
var config int MaxTiles;
var config int MaxLOS;
var config float CautionRoutePenalty;
var config float UnknownRoutePenalty;

/** Per-mover view used only inside one call to ChooseMove. Distances are world units. */
struct ContactObserver
{
    var int UnitID;
    var int GroupID;
    var TTile Origin;
    var float Sight;
    var float Detection;
    var float Advance;
    var bool bLimited;
    var bool bCannotDetectHidden;
    var bool bRecentGoal;
    var bool bObservedHeading;
    var TTile ContinuedHeading;
    var array<TTile> Directions;
};

/** One XYZ tile. The same tile may be crossed now or occupied during the enemy turn. */
struct ContactField
{
    var TTile Location;
    var int EntryBand;
    var int EntryGroup;
    var int EntryViewer, EndViewer;
    var string EndReason;
    var bool bForecast;
    var int EndBand;
    var int EndGroup;
    var array<int> EntryGroups;
    var array<int> PossibleGroups;
    var array<int> RevealGroups;
};

var private XComGameState_Unit FieldMover;
var private XComWorldData FieldWorld;
var private XComGameStateHistory FieldHistory;
var private int FieldFrame;
var private int FieldRebuilds;
var private bool bFieldIncomplete;
var private array<ContactObserver> Observers;
var private array<ContactField> Fields;
var private int ForecastRays;
var private int RoadBand, RoadGroup, LandingBand, LandingGroup;
var private int AfterRevealCount;
var private array<int> FixedGroups, SampleGroups;
var private bool bCompareTeam, bMoreFronts;
var private int TeamCount;
var private array<TTile> SupportTiles;
// Scratch viewer list, immediate contacts and post-break contacts stay distinct.
var private array<int> DetectedGroups, RoadContacts, ExposedRoute;
var private bool bRouteIncomplete;
var private int FieldViewer, RoadViewer, LandingViewer;
var private string FieldReason, LandingReason;
var private bool bOpeningView;
var private int IntendedGroup;
var private array<int> LosingConcealment, ExposedMembers, AdditionalGroups;
var private string RevealWitnesses;
var private bool bUncertainReveal;

/** Guard every lookup against a new frame, map rebuild, unit replacement or lost control. */
private function bool FieldIsCurrent()
{
    return FieldMover != none && FieldWorld != none && FieldHistory != none
        && class'APX_FullIntel'.default.EnableFullIntel
        && FieldWorld == `XWORLD && FieldWorld.NumRebuilds == FieldRebuilds
        && FieldHistory == `XCOMHISTORY && FieldHistory.GetCurrentHistoryIndex() == FieldFrame
        && FieldHistory.GetGameStateForObjectID(FieldMover.ObjectID) == FieldMover
        && `TACTICALRULES != none && `TACTICALRULES.VisibilityMgr != none
        && FieldMover.GetTeam() == eTeam_XCom
        && FieldMover.GetAssociatedPlayerID() == `TACTICALRULES.GetLocalClientPlayerObjectID();
}

/** Cache each eligible unengaged observer once. A squad seeing a patrol
 * from concealment does not imply the patrol has engaged the squad.
 */
private function AddFieldObserver(int UnitID)
{
    local XComGameState_Unit Enemy;
    local XComGameState_AIGroup Group;
    local ContactObserver Observer;
    local int Index;

    Enemy = XComGameState_Unit(FieldHistory.GetGameStateForObjectID(UnitID, eReturnType_Reference, FieldFrame));
    // BuildSnapshot also feeds civilians to the concealment check. They
    // are not a missing combat patrol and remain in the full route check.
    if (Enemy != none && Enemy.ObjectID == UnitID && Enemy.IsCivilian())
        return;
    if (Enemy == none || Enemy.ObjectID != UnitID || Enemy.bRemoved || Enemy.bRemovedFromPlay
        || !Enemy.IsAlive() || Enemy.IsIncapacitated() || !FieldMover.IsEnemyUnit(Enemy)
        || FieldWorld.IsTileOutOfRange(Enemy.TileLocation))
    {
        bFieldIncomplete = true;
        return;
    }
    Group = VerifiedMeleeContactGroup(Enemy, FieldFrame);
    if (Group == none)
    {
        bFieldIncomplete = true;
        return;
    }
    if (Group.IsEngaged())
        return;
    Observer.bCannotDetectHidden = FieldMover.IsConcealed() && !FieldMover.UnitBreaksConcealment(Enemy);
    Observer.Sight = `METERSTOUNITS(Enemy.GetVisibilityRadius());
    Observer.Advance = `METERSTOUNITS(Enemy.GetCurrentStat(eStat_Mobility));
    Observer.bLimited = FieldMover.IsConcealed() && !Enemy.DoesUnitBreaksConcealmentIgnoringDistance();
    if (Observer.bLimited)
        Observer.Detection = FieldMover.GetConcealmentDetectionDistance(Enemy);
    if (!SupportsAnchorVisibility(FieldMover.UnitSize, Enemy.UnitSize) || Observer.Sight <= 0.0
        || Observer.Advance < 0.0 || Observer.Detection < 0.0)
    {
        bFieldIncomplete = true;
        return;
    }
    Observer.UnitID = UnitID;
    Observer.GroupID = Group.ObjectID;
    Observer.Origin = Enemy.TileLocation;
    Index = Observers.Find('GroupID', Observer.GroupID);
    if (Index != INDEX_NONE && Observers[Index].Directions.Length > 0)
    {
        Observer.Directions = Observers[Index].Directions;
        Observer.bRecentGoal = Observers[Index].bRecentGoal;
    }
    else if (!bOpeningView && Observer.Advance > 0.0)
    {
        Observer.bRecentGoal = HasRecentDestination(Group, Enemy.GetAssociatedPlayerID());
        PatrolCandidates(Group, FieldFrame, Enemy.GetAssociatedPlayerID(), Observer.Directions);
    }
    // The fallback belongs to this member only, never to the shared list.
    if (!bOpeningView && !Observer.bRecentGoal && Observer.Advance > 0.0)
        Observer.bObservedHeading = ContinueHeading(Enemy.TurnStartLocation, Observer.Origin,
            Observer.Advance, Observer.ContinuedHeading);
    Observers.AddItem(Observer);
}

/** Add a possible continuation of an observed planar displacement. Reject
 * default starts, vertical transitions, impossible jumps and off-map samples.
 * This never establishes a registered patrol, a route, or a future AI choice.
 */
private function bool ContinueHeading(TTile Start, TTile Origin, float Allowance, out TTile Future)
{
    local float Length;

    if (Start == Origin || Start.Z != Origin.Z || (Start.X == 0 && Start.Y == 0 && Start.Z == 0)
        || FieldWorld == none || FieldWorld.IsTileOutOfRange(Start))
        return false;
    Length = VSize(FieldWorld.GetPositionFromTileCoordinates(Origin)
        - FieldWorld.GetPositionFromTileCoordinates(Start));
    if (Length <= 0.0 || Length > Allowance)
        return false;
    Future = Origin;
    Future.X += Origin.X - Start.X;
    Future.Y += Origin.Y - Start.Y;
    return !FieldWorld.IsTileOutOfRange(Future);
}

/** Initialize a single-use comparison. A truncated snapshot is never a green field. */
function BeginFields(XComGameState_Unit Soldier, const out array<StateObjectReference> KnownUnits,
    bool bComplete, int HistoryIndex, optional bool bForOpening)
{
    local StateObjectReference Ref;

    FieldMover = Soldier;
    FieldWorld = `XWORLD;
    FieldHistory = `XCOMHISTORY;
    FieldFrame = HistoryIndex;
    bOpeningView = bForOpening;
    bCompareTeam = false;
    bMoreFronts = false;
    FixedGroups.Length = 0;
    SupportTiles.Length = 0;
    RoadContacts.Length = 0;
    ExposedRoute.Length = 0;
    TeamCount = 0;
    IntendedGroup = 0;
    LosingConcealment.Length = 0;
    ExposedMembers.Length = 0;
    AdditionalGroups.Length = 0;
    RevealWitnesses = "";
    bUncertainReveal = false;
    Fields.Length = 0;
    Observers.Length = 0;
    ForecastRays = 0;
    bFieldIncomplete = true;
    if (FieldWorld == none)
        return;
    FieldRebuilds = FieldWorld.NumRebuilds;
    if (!FieldIsCurrent() || !bComplete || KnownUnits.Length > 64 || Soldier.UnitSize != 1)
        return;
    bFieldIncomplete = false;
    foreach KnownUnits(Ref)
    {
        AddFieldObserver(Ref.ObjectID);
    }
}

/** Query viewers of the entered location from the enemy side. Native basic
 * visibility includes peeks. Stationary cover cannot protect a moving scout.
 * A positive group ID denotes the immediate detection condition, not a
 * promise about later scripted reactions. Zero means no match, -1 unknown.
 * Keep all distinct ordinary sight groups for the conditional reveal case,
 * even after finding a current witness. Never widen the actual detection zone.
 */
private function int EntryWitness(TTile Tile, out array<int> RevealGroups)
{
    local array<GameRulesCache_VisibilityInfo> Viewers;
    local GameRulesCache_VisibilityInfo Info;
    local int Index, Result;

    FieldViewer = 0;
    RevealGroups.Length = 0;
    DetectedGroups.Length = 0;
    if (bFieldIncomplete)
        Result = -1;
    if (Observers.Length == 0)
        return Result;
    `TACTICALRULES.VisibilityMgr.GetAllViewersOfLocation(Tile, Viewers, class'XComGameState_Unit', FieldFrame);
    foreach Viewers(Info)
    {
        Index = Observers.Find('UnitID', Info.SourceID);
        if (Index == INDEX_NONE || !Info.bVisibleBasic)
            continue;
        if (RevealGroups.Find(Observers[Index].GroupID) == INDEX_NONE)
            RevealGroups.AddItem(Observers[Index].GroupID);
        if (Observers[Index].bCannotDetectHidden)
            continue;
        if (Observers[Index].bLimited && Info.DefaultTargetDist < 0.0)
        {
            if (Result <= 0)
                Result = -1;
        }
        else if (!Observers[Index].bLimited || Info.DefaultTargetDist <= Square(Observers[Index].Detection))
        {
            if (DetectedGroups.Find(Observers[Index].GroupID) == INDEX_NONE)
                DetectedGroups.AddItem(Observers[Index].GroupID);
            if (Result <= 0)
            {
                Result = Observers[Index].GroupID;
                FieldViewer = Info.SourceID;
            }
        }
    }
    return Result;
}

/** Sample the observer's ordinary travel toward one possible SDK goal.
 * Only the stationary concealed target gets directional cover. Return 1
 * for a possible encounter, 0 for no sampled exposure, -1 if unresolved.
 */
private function int ApproachWitness(const out ContactObserver Observer, TTile Goal, TTile Tile)
{
    local TTile Sample, Previous;
    local vector Origin, Position, Landing;
    local float Distance, Angle;
    local int Segment, Result;
    local GameRulesCache_VisibilityInfo Info;

    Origin = FieldWorld.GetPositionFromTileCoordinates(Observer.Origin);
    Landing = FieldWorld.GetPositionFromTileCoordinates(Tile);
    Previous = Observer.Origin;
    for (Segment = 1; Segment <= 2; ++Segment)
    {
        Sample = ProjectApproach(Origin, Goal, Observer.Advance * 0.5 * Segment);
        if (Sample == Previous)
            continue;
        Previous = Sample;
        if (FieldWorld.IsTileOutOfRange(Sample))
        {
            Result = -1;
            continue;
        }
        Position = FieldWorld.GetPositionFromTileCoordinates(Sample);
        Distance = VSizeSq(Position - Landing);
        if (Distance > Square(Observer.Sight + 200.0)
            || (Observer.bLimited && Distance > Square(Observer.Detection + 200.0)))
            continue;
        if (ForecastRays >= 96)
            return -1;
        ForecastRays += 1;
        if (!FieldWorld.CanSeeTileToTile(Sample, Tile, Info))
            continue;
        if (Info.DefaultTargetDist < 0.0)
        {
            Result = -1;
            continue;
        }
        if (Info.DefaultTargetDist > Square(Observer.Sight)
            || (Observer.bLimited && Info.DefaultTargetDist > Square(Observer.Detection)))
            continue;
        if (!FieldMover.IsConcealed() || !FieldMover.CanTakeCover()
            || FieldWorld.GetCoverTypeForTarget(Position, Landing, Angle) == CT_None)
            return 1;
    }
    return Result;
}

/** Forecast only at the destination. A possible group outweighs unknown
 * directions. Missing goals are irrelevant outside an ordinary move plus sight.
 */
private function int ForecastWitness(TTile Tile)
{
    local ContactObserver Observer;
    local TTile Goal;
    local vector Position;
    local float Reach;
    local int Result, Exposure;

    FieldViewer = 0;
    FieldReason = "no_sample_contact";
    SampleGroups.Length = 0;
    Position = FieldWorld.GetPositionFromTileCoordinates(Tile);
    foreach Observers(Observer)
    {
        if (Observer.bCannotDetectHidden || Observer.Advance <= 0.0)
            continue;
        Reach = Observer.Sight;
        if (Observer.bLimited)
            Reach = FMin(Reach, Observer.Detection);
        if (VSizeSq(Position - FieldWorld.GetPositionFromTileCoordinates(Observer.Origin))
            > Square(Reach + Observer.Advance + 200.0))
            continue;
        if (Observer.Directions.Length == 0)
        {
            Result = -1;
            if (SampleGroups.Length == 0)
                FieldReason = "missing_direction";
        }
        if (Observer.bObservedHeading && SampleGroups.Find(Observer.GroupID) == INDEX_NONE)
        {
            Exposure = ApproachWitness(Observer, Observer.ContinuedHeading, Tile);
            if (Exposure > 0)
            {
                if (SampleGroups.Length == 0)
                {
                    FieldViewer = Observer.UnitID;
                    FieldReason = "observed_displacement";
                }
                SampleGroups.AddItem(Observer.GroupID);
                continue;
            }
            if (Exposure < 0)
                Result = -1;
        }
        foreach Observer.Directions(Goal)
        {
            Exposure = ApproachWitness(Observer, Goal, Tile);
            if (Exposure > 0)
            {
                if (SampleGroups.Length == 0)
                {
                    FieldViewer = Observer.UnitID;
                    FieldReason = "sample_without_recent_goal";
                    if (Observer.bRecentGoal)
                        FieldReason = "sample_with_recent_goal";
                }
                if (SampleGroups.Find(Observer.GroupID) == INDEX_NONE)
                    SampleGroups.AddItem(Observer.GroupID);
                break;
            }
            if (Exposure < 0)
            {
                Result = -1;
                if (SampleGroups.Length == 0)
                    FieldReason = "geometry_or_budget";
            }
        }
    }
    if (SampleGroups.Length > 0)
        return SampleGroups[0];
    return Result;
}

/** Union by actual AI group, independent of observer order and roster size. */
private static function AddFronts(const out array<int> Sources, out array<int> UnionGroups)
{
    local int Identity;

    foreach Sources(Identity)
    {
        if (Identity > 0 && UnionGroups.Find(Identity) == INDEX_NONE)
            UnionGroups.AddItem(Identity);
    }
}

/** Cache the other positions once. Basic sight is conditional on revealing
 * the squad. Only use ordinary movement forecasts for already visible pairs.
 * No AP or reaction requirement for a stationary soldier to be at risk. */
function BeginTeamComparison()
{
    local XComGameState_Unit Member;
    local array<int> SightGroups;
    local int Count, SavedRays;

    if (!FieldIsCurrent() || bOpeningView || bFieldIncomplete || bCompareTeam)
        return;
    bCompareTeam = true;
    SavedRays = ForecastRays;
    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Member)
    {
        if (Member == FieldMover || Member.UnitSize != 1
            || !class'APX_SquadPlanner'.static.IsLocalSoldier(Member, FieldMover.GetAssociatedPlayerID()))
            continue;
        if (Count >= 8)
            break;
        Count += 1;
        SupportTiles.AddItem(Member.TileLocation);
        EntryWitness(Member.TileLocation, SightGroups);
        if (!Member.IsConcealed() || FieldMover.IsConcealed())
            AddFronts(SightGroups, FixedGroups);
        if (!Member.IsConcealed() && !FieldMover.IsConcealed() && ForecastRays < 48)
        {
            ForecastWitness(Member.TileLocation);
            AddFronts(SampleGroups, FixedGroups);
        }
    }
    // Keep an independent ceiling for the moving unit's 96 rays.
    ForecastRays = SavedRays;
}

/** An extra group matters even if another soldier covers the first one.
 * Do not charge a second time for a front already facing the static squad. */
private function bool ExtendsFronts(ContactField Cell)
{
    local array<int> Combined;

    Combined = FixedGroups;
    AddFronts(RoadContacts, Combined);
    AddFronts(ExposedRoute, Combined);
    AddFronts(Cell.PossibleGroups, Combined);
    AddFronts(Cell.RevealGroups, Combined);
    if (Cell.EndGroup > 0 && Combined.Find(Cell.EndGroup) == INDEX_NONE)
        Combined.AddItem(Cell.EndGroup);
    TeamCount = Combined.Length;
    return TeamCount > Max(1, FixedGroups.Length);
}

/** Store at most 48 distinct XYZ queries per mover. A cached crossing
 * still gets its own forecast when later considered as a stopping place.
 */
private function int ReadField(TTile Tile, bool bLanding)
{
    local ContactField Cell;
    local int Index, Witness;

    Index = Fields.Find('Location', Tile);
    if (Index == INDEX_NONE)
    {
        if (Fields.Length >= 48 || FieldWorld.IsTileOutOfRange(Tile))
            return -1;
        Cell.Location = Tile;
        Witness = EntryWitness(Tile, Cell.RevealGroups);
        Cell.EntryGroups = DetectedGroups;
        if (Witness > 0)
        {
            Cell.EntryBand = 2;
            Cell.EntryGroup = Witness;
        }
        else
            Cell.EntryBand = Witness;
        Cell.EntryViewer = FieldViewer;
        Cell.EndViewer = FieldViewer;
        Cell.EndReason = "entry";
        Cell.EndBand = Cell.EntryBand;
        Cell.EndGroup = Cell.EntryGroup;
        Index = Fields.Length;
        Fields.AddItem(Cell);
    }
    if (bLanding && !Fields[Index].bForecast && Fields[Index].EntryBand != 2)
    {
        Witness = ForecastWitness(Tile);
        Fields[Index].PossibleGroups = SampleGroups;
        Fields[Index].EndViewer = FieldViewer;
        Fields[Index].EndReason = FieldReason;
        Fields[Index].bForecast = true;
        if (Witness > 0)
        {
            Fields[Index].EndBand = 1;
            Fields[Index].EndGroup = Witness;
        }
        else if (Witness < 0)
            Fields[Index].EndBand = -1;
    }
    return Index;
}

/** Return 2 red, 1 yellow, -1 unknown or 0 green. Keep the two
 * witnesses separate even if a dangerous crossing ends on a green tile.
 */
function int RouteBand(const out array<TTile> Path)
{
    local int Step, Index, EndIndex;

    RoadContacts.Length = 0;
    ExposedRoute.Length = 0;
    bRouteIncomplete = true;

    bMoreFronts = false;
    TeamCount = 0;
    RoadViewer = 0;
    LandingViewer = 0;
    LandingReason = "missing_field";
    RoadBand = -1;
    LandingBand = -1;
    AfterRevealCount = -1;
    RoadGroup = 0;
    LandingGroup = 0;
    if (!FieldIsCurrent() || Path.Length < 2 || Path.Length > 128 || Path[0] != FieldMover.TileLocation)
        return -1;
    Index = ReadField(Path[Path.Length - 1], true);
    EndIndex = Index;
    bRouteIncomplete = bFieldIncomplete || Index < 0;
    if (Index >= 0)
    {
        LandingBand = Fields[Index].EndBand;
        LandingGroup = Fields[Index].EndGroup;
        LandingViewer = Fields[Index].EndViewer;
        LandingReason = Fields[Index].EndReason;
        if (LandingBand < 0)
            bRouteIncomplete = true;
        if (!bFieldIncomplete || Fields[Index].RevealGroups.Length > 0)
            AfterRevealCount = Fields[Index].RevealGroups.Length;
    }
    RoadBand = 0;
    for (Step = 1; Step < Path.Length - 1; ++Step)
    {
        Index = ReadField(Path[Step], false);
        if (Index < 0 || Fields[Index].EntryBand < 0)
        {
            bRouteIncomplete = true;
            if (RoadBand != 2)
                RoadBand = -1;
            continue;
        }
        IncludeStep(Fields[Index]);
        if (Fields[Index].EntryBand == 2 && RoadBand != 2)
        {
            RoadBand = 2;
            RoadGroup = Fields[Index].EntryGroup;
            RoadViewer = Fields[Index].EntryViewer;
        }
    }
    if (EndIndex >= 0)
    {
        IncludeStep(Fields[EndIndex]);
        if (bCompareTeam)
            bMoreFronts = ExtendsFronts(Fields[EndIndex]);
    }
    if (!FieldIsCurrent())
    {
        bMoreFronts = false;
        TeamCount = 0;
        RoadViewer = 0;
        LandingViewer = 0;
        LandingReason = "stale";
        bRouteIncomplete = true;
        RoadContacts.Length = 0;
        ExposedRoute.Length = 0;
        RoadBand = -1;
        LandingBand = -1;
        AfterRevealCount = -1;
        RoadGroup = 0;
        LandingGroup = 0;
        return -1;
    }
    if (RoadBand > 0 || LandingBand > 0)
        return Max(RoadBand, LandingBand);
    return Min(RoadBand, LandingBand);
}

/** Union valid, unengaged witnesses in travel order. Sight before
 * detection does not expose a concealed scout retroactively.
 */
private function IncludeStep(ContactField Cell)
{
    AddFronts(Cell.EntryGroups, RoadContacts);
    if (RoadContacts.Length > 0)
        AddFronts(Cell.RevealGroups, ExposedRoute);
}

/** Return a lower bound from this path only. Possible future patrol
 * positions and unrelated teammates cannot trigger the double-entry hold.
 */
function bool MultipleEntry()
{
    return FieldIsCurrent() && (RoadContacts.Length > 1 || ExposedRoute.Length > 1);
}

/** Compare a candidate with the same team's current support distances.
 * Only new separation beyond eight tiles costs value. A high difference
 * counts as one extra step per two levels. Clustering gains no bonus.
 */
private function float Separation(TTile Tile)
{
    local TTile MemberTile;
    local float Distance, Far, Total;

    Far = 0.0;
    Total = 0.0;
    foreach SupportTiles(MemberTile)
    {
        Distance = Sqrt(Square(float(Tile.X - MemberTile.X)) + Square(float(Tile.Y - MemberTile.Y)))
            + 0.5 * Abs(float(Tile.Z - MemberTile.Z));
        Distance = FMax(0.0, Distance - 8.0);
        Far = FMax(Far, Distance);
        Total += Distance;
    }
    return Far + Total / Max(1, SupportTiles.Length);
}

/** Apply only to ordinary pre-contact competition. Keep a last advance
 * above routine overwatch. The controller checks urgent cases separately.
 */
function float TeamEntryValue(float Score, const out array<TTile> Path)
{
    local float Extra, Terrain;

    if (!FieldIsCurrent() || Path.Length < 2 || Path[0] != FieldMover.TileLocation || Score <= 2.0)
        return Score;
    if (bCompareTeam && SupportTiles.Length > 0)
    {
        Extra = Separation(Path[Path.Length - 1]) - Separation(Path[0]);
        // Include the wider ordinary LOS after an opening shot. A scout
        // returning toward the team never pays for existing separation.
        if (Extra > 0.0 && (bMoreFronts || (AfterRevealCount > 1 && FieldMover.IsConcealed())))
            Score = FMax(2.01, Score - FMin(12.0, Extra * 2.0));
        Score = FMax(2.01, Score - FClamp(3.0 * Extra, 0.0, 20.0));
        Terrain = class'APX_ChainRisk'.static.Exposure(FieldMover, Path[Path.Length - 1], SupportTiles);
        // Modest setup cost only. A possible future strike has no measured probability.
        if (Terrain > 0.0)
            Score = FMax(2.01, Score - FMin(14.0, 0.25 * Terrain));
    }
    if (MultipleEntry())
        return 2.0 + (Score - 2.0) * 0.20;
    return Score;
}

/** Before the intended target is known, two independent groups able to
 * see a concealed mover after a break warrant caution, never immediate red.
 */
function int PlanningBand(const out array<TTile> Path)
{
    local int Band;

    Band = RouteBand(Path);
    if (Band <= 0 && (bMoreFronts || (AfterRevealCount > 1 && FieldMover.IsConcealed())))
        return 1;
    return Band;
}

/** Price only the gain above the normal threshold. Do not remove the last
 * useful move or charge the same caution twice. No bonus for missing data.
 */
function float RankField(int Band, float Value, float Threshold, int ChargedStatus)
{
    local float Weight;

    if (Value <= Threshold || Band == 0 || (ChargedStatus == 1 && !bMoreFronts && !MultipleEntry()))
        return Value;
    if (MultipleEntry())
        Weight = 0.05;
    else if (bMoreFronts)
        Weight = 0.10;
    else if (Band == 2)
        Weight = 0.25;
    else if (Band == 1)
        Weight = 0.60;
    else
        Weight = 0.80;
    if (ChargedStatus < 0 && Band < 0)
        return Value;
    return Threshold + (Value - Threshold) * Weight;
}

/** Identify the actual candidate, including a replacement path. This
 * diagnostic is produced before squad arbitration and is not a move receipt.
 */
function string DescribeFields(const out array<TTile> Path)
{
    local int Band;
    local TTile Tile;

    if (Path.Length < 2 || FieldMover == none)
        return "band=-1 reason=no_route";
    Tile = Path[Path.Length - 1];
    Band = PlanningBand(Path);
    return "unit=" $ FieldMover.ObjectID @ "history=" $ FieldFrame
        @ "tile=" $ Tile.X $ "," $ Tile.Y $ "," $ Tile.Z @ "band=" $ Band
        @ "crossing=" $ RoadBand @ "crossing_group=" $ RoadGroup
        @ "landing=" $ LandingBand @ "landing_group=" $ LandingGroup
        @ "crossing_viewer=" $ RoadViewer @ "landing_viewer=" $ LandingViewer
        @ "direction=observer_to_tile forecast=" $ LandingReason
        @ "ordinary_sight_groups=" $ AfterRevealCount
        @ "fixed_fronts=" $ FixedGroups.Length @ "team_fronts=" $ TeamCount
        @ "adds_front=" $ string(bMoreFronts)
        @ "entry_groups=" $ RoadContacts.Length @ "exposed_groups=" $ ExposedRoute.Length
        @ "partial=" $ string(bRouteIncomplete)
        @ "fields=" $ Fields.Length @ "forecast_rays=" $ ForecastRays;
}

/** Establish the one deliberate primary group for an ordinary attack.
 * An area without a primary target has no such exclusion.
 */
function SetOpeningTarget(XComGameState_Unit Enemy)
{
    local XComGameState_AIGroup Group;

    IntendedGroup = 0;
    if (Enemy != none && FieldIsCurrent() && FieldMover.IsEnemyUnit(Enemy))
    {
        Group = VerifiedMeleeContactGroup(Enemy, FieldFrame);
        if (Group != none)
            IntendedGroup = Group.ObjectID;
        else
            bUncertainReveal = true;
    }
}

/** Collect a unique set of other unengaged groups seeing this member if
 * the squad breaks concealment. Do not require remaining AP for exposure.
 */
function ObserveReveal(XComGameState_Unit Member, name Outcome)
{
    local int Index, GroupID;

    if (Outcome == 'retained')
        return;
    if (Outcome != 'revealed' || Member.UnitSize != 1 || !FieldIsCurrent())
    {
        bUncertainReveal = true;
        return;
    }
    LosingConcealment.AddItem(Member.ObjectID);
    Index = ReadField(Member.TileLocation, false);
    if (Index < 0)
    {
        bUncertainReveal = true;
        return;
    }
    foreach Fields[Index].RevealGroups(GroupID)
    {
        if (GroupID == IntendedGroup)
            continue;
        if (AdditionalGroups.Find(GroupID) == INDEX_NONE)
            AdditionalGroups.AddItem(GroupID);
        if (ExposedMembers.Find(Member.ObjectID) == INDEX_NONE)
            ExposedMembers.AddItem(Member.ObjectID);
        if (Len(RevealWitnesses) < 280)
            RevealWitnesses $= " exposed=" $ Member.ObjectID $ ":" $ GroupID;
    }
}

/** A corrective move requires affirmative evidence of exposure in this frame. */
function bool NeedsRevealMove(int UnitID)
{
    return !bFieldIncomplete && !bUncertainReveal && IntendedGroup > 0
        && ExposedMembers.Find(UnitID) != INDEX_NONE && FieldIsCurrent();
}

/** A setup step must not put a newly revealed participant in another
 * group's ordinary sight. Other route and legal-shot gates still apply.
 */
function bool SafeAfterOpening(int UnitID, TTile Tile)
{
    local int Index, GroupID;

    if (!FieldIsCurrent() || bFieldIncomplete || bUncertainReveal || IntendedGroup <= 0)
        return false;
    if (LosingConcealment.Find(UnitID) == INDEX_NONE)
        return true;
    Index = ReadField(Tile, false);
    if (Index < 0)
        return false;
    foreach Fields[Index].RevealGroups(GroupID)
    {
        if (GroupID != IntendedGroup)
            return false;
    }
    return FieldIsCurrent();
}

/** Report the conditional exposure before any preparation is chosen. */
function string DescribeReveal()
{
    return "opener=" $ FieldMover.ObjectID @ "history=" $ FieldFrame
        @ "primary_group=" $ IntendedGroup @ "losing=" $ LosingConcealment.Length
        @ "other_groups=" $ AdditionalGroups.Length @ "exposed_units=" $ ExposedMembers.Length
        @ "partial=" $ string(bFieldIncomplete || bUncertainReveal || !FieldIsCurrent()) $ RevealWitnesses;
}

// A single anchor ray is not the native multi-tile visibility footprint.
// Unsupported sizes must remain unknown until all occupied tiles are assessed.
static function bool SupportsAnchorVisibility(int MovingSize, int DetectorSize)
{
    return MovingSize == 1 && DetectorSize == 1;
}

// This is an estimate of native concealment conditions, not an attack target.
// When a DETECTOR moves to observe a stationary target, directional cover
// matters. A moving concealed soldier does not gain that cover exception.
static function bool ConcealedContactPossible(bool bNativeLOS, bool bStationary,
    bool bDirectionCovered, float DistSq, float SightRadius,
    float DetectionRadius, bool bIgnoreDistance)
{
    if (!bNativeLOS || (bStationary && bDirectionCovered))
        return false;
    if (DistSq > FMax(0.0, SightRadius) * FMax(0.0, SightRadius))
        return false;
    return bIgnoreDistance || DistSq <= FMax(0.0, DetectionRadius) * FMax(0.0, DetectionRadius);
}

static function bool SnapshotBudgetsValid(int Groups, int Members,
    int Detectors, int Tiles, int LOS)
{
    return Groups > 0 && Members > 0 && Detectors > 0 && Tiles > 0 && LOS > 0;
}

/** Bound configured pair work; a missing/nonpositive older INI uses the stock default. */
static function int RoutineDetectorBudget(int Configured)
{
    if (Configured <= 0)
        return 1024;
    return Clamp(Configured, 1, 1024);
}

/** Leave room for a full 32-tile ordinary path even with a small configured
 * budget. Reserve up to one short partner search from the original pool.
 */
static function int ContactReserve(int InitialTiles)
{
    return Min(8, Max(0, InitialTiles - 32));
}

/**
 * Allocate the remaining shared tile work across acting own units, including
 * this one. Unspent work returns to the same decision pool; no new allowance.
 * At least one tile may be attempted while work remains. Other consumers and
 * active patrol preparation keep the original shared-budget policy.
 */
static function int RoutineContactTileShare(int RemainingTiles, int UnitsRemaining)
{
    if (RemainingTiles <= 0)
        return 0;
    return Min(RemainingTiles, Max(1, RemainingTiles / Max(1, UnitsRemaining)));
}

/** Capture the assessment of this particular path, not a later candidate.
 * Tiles are the local allowance at assessment time; pairs and LOS are shared.
 * This string is forwarded with the candidate and emitted only at dispatch.
 */
static function string DescribeRouteContact(int Status, string Reason,
    int RemainingDetectors, int RemainingTiles, int RemainingLOS)
{
    return "status=" $ Status @ "reason=" $ Reason
        @ "tile_allowance_left=" $ RemainingTiles
        @ "pairs_left=" $ RemainingDetectors @ "los_left=" $ RemainingLOS;
}

/**
 * Bound worst-case routine detector/tile work before starting another route.
 * The current route may finish earlier on positive caution evidence.
 * This is a work reservation, never a proof of clear geometry or LOS.
 */
static function bool HasRoutinePairBudget(int MovedTiles, int DetectorsPerTile,
    int RemainingDetectors)
{
    return MovedTiles > 0 && MovedTiles <= 128
        && DetectorsPerTile >= 0 && DetectorsPerTile <= 64
        && RemainingDetectors > 0
        && RemainingDetectors >= MovedTiles * DetectorsPerTile;
}

// A dangerous middle tile cannot be erased by a safe endpoint; an
// unknown sample cannot certify a route as Clear.
static function int CombineRouteStatus(int CurrentStatus, int SampleStatus)
{
    if (CurrentStatus == 1 || SampleStatus == 1)
        return 1;
    if (CurrentStatus < 0 || SampleStatus < 0)
        return -1;
    return 0;
}

static function float PathStatusPenalty(int Status)
{
    if (Status == 1)
        return FClamp(default.CautionRoutePenalty, 0.0, 60.0);
    if (Status < 0)
        return FClamp(default.UnknownRoutePenalty, 0.0, 30.0);
    return 0.0;
}

// Called only once per APX_Controller.MakeDecision. All soldiers/candidates
// reuse these references and the same remaining integer budgets. A snapshot
// containing truncated actors is never allowed to certify a Clear corridor.
static function bool BuildSnapshot(XComGameState_Unit Soldier,
    out array<StateObjectReference> KnownUnits,
    out array<StateObjectReference> KnownInteractives,
    out string Reason, out int RemainingGroups, out int RemainingMembers,
    optional out StateObjectReference PatrolGroup, optional out TTile PatrolWaypoint,
    optional out string PatrolSelectionEvidence)
{
    local array<StateObjectReference> VisibleObjects;
    local StateObjectReference Ref;
    local XComGameState_Unit UnitState;
    local XComGameState_InteractiveObject Interactive;
    local XComGameState_AIGroup Group;
    local int Index, Scanned, UnlistedPatrols, UnobservedMotion, AtTurnStart;
    local float PatrolDistanceSq, BestPatrolDistanceSq;
    local vector ScoutPosition;
    local string PatrolReason, SelectedEvidence, GroupNotes, Omission;

    KnownUnits.Length = 0;
    KnownInteractives.Length = 0;
    PatrolGroup.ObjectID = 0;
    PatrolSelectionEvidence = "not_observed";
    BestPatrolDistanceSq = 1000000000000.0;
    Reason = "none";
    if (Soldier == none || `XCOMHISTORY == none || `XWORLD == none
        || `TACTICALRULES == none)
    {
        Reason = "world_or_soldier_unavailable";
        return false;
    }
    if (!class'APX_FullIntel'.default.EnableFullIntel)
    {
        // No read across the user's native visibility boundary.
        Reason = "limited_visibility";
        return false;
    }
    if (Soldier.GetTeam() != eTeam_XCom
        || Soldier.GetAssociatedPlayerID() != `TACTICALRULES.GetLocalClientPlayerObjectID())
    {
        Reason = "invalid_local_owner";
        return false;
    }
    class'APX_FullIntel'.static.GetKnownEnemies(Soldier, KnownUnits);
    if (KnownUnits.Length > Clamp(default.MaxDetectors, 1, 64))
    {
        Reason = "detector_snapshot_truncated";
        return false;
    }
    class'X2TacticalVisibilityHelpers'.static.GetAllVisibleObjectsForPlayer(
        Soldier.GetAssociatedPlayerID(), VisibleObjects, , -1, true);
    if (VisibleObjects.Length > 256)
    {
        Reason = "visible_object_snapshot_truncated";
        return false;
    }
    for (Index = 0; Index < VisibleObjects.Length; ++Index)
    {
        Ref = VisibleObjects[Index];
        UnitState = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
        if (UnitState != none && UnitState.IsCivilian() && UnitState.IsAlive()
            && !UnitState.bRemovedFromPlay && UnitState.GetMyTemplate() != none
            && !UnitState.GetMyTemplate().bIsCosmetic
            && KnownUnits.Find('ObjectID', Ref.ObjectID) == INDEX_NONE)
            KnownUnits.AddItem(Ref);
        Interactive = XComGameState_InteractiveObject(
            `XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
        if (Interactive != none && !Interactive.bRemovedFromPlay
            && !Interactive.bHasBeenHacked && Interactive.DetectionRange > 0.0)
            KnownInteractives.AddItem(Ref);
        if (KnownUnits.Length + KnownInteractives.Length > Clamp(default.MaxDetectors, 1, 64))
        {
            Reason = "detector_snapshot_truncated";
            return false;
        }
    }

    // Patrol lists and their clock may be stale. We check all groups once,
    // including member-ref budget. The waypoint NEVER narrows a safety radius.
    ScoutPosition = `XWORLD.GetPositionFromTileCoordinates(Soldier.TileLocation);
    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_AIGroup', Group)
    {
        if (RemainingGroups <= 0)
        {
            Reason = "group_budget";
            PatrolGroup.ObjectID = 0;
            PatrolSelectionEvidence = Reason;
            return false;
        }
        --RemainingGroups;
        if (Group == none || Group.bRemoved)
            continue;
        ++Scanned;
        if (!class'APX_PatrolKnowledge'.static.StoredPatrolEvidence(
            Group, Soldier.GetAssociatedPlayerID(), RemainingMembers, PatrolReason, Omission))
        {
            // Keep the rejection of each examined roster separate from the summary.
            GroupNotes $= " g" $ Group.ObjectID $ "=";
            if (PatrolReason == "not_listed_patrol")
                GroupNotes $= Omission;
            else
                GroupNotes $= PatrolReason;
            if (PatrolReason == "patrol_no_net_displacement")
            {
                ++AtTurnStart;
                continue;
            }
            if (PatrolReason == "patrol_motion_unobserved")
            {
                ++UnobservedMotion;
                continue;
            }
            if (PatrolReason != "not_listed_patrol")
            {
                // Incomplete stored metadata fails closed; do not silently
                // promote a group observed by the recorder to a real patrol.
                PatrolSelectionEvidence = PatrolReason $ GroupNotes;
                Reason = PatrolReason;
                PatrolGroup.ObjectID = 0;
                return false;
            }
            ++UnlistedPatrols;
        }
        else
        {
            GroupNotes $= " g" $ Group.ObjectID $ "=" $ PatrolReason;
            // Prefer the nearest VALID current waypoint, not the iteration
            // order of arbitrary AIGroup state IDs. It remains only a
            // snapshot ranking, never a native future route forecast.
            PatrolDistanceSq = VSizeSq(Group.CurrentTargetLocation - ScoutPosition);
            if (PatrolGroup.ObjectID == 0 || PatrolDistanceSq < BestPatrolDistanceSq)
            {
                BestPatrolDistanceSq = PatrolDistanceSq;
                PatrolGroup.ObjectID = Group.ObjectID;
                SelectedEvidence = PatrolReason;
                PatrolWaypoint = `XWORLD.GetTileCoordinatesFromPosition(
                    Group.CurrentTargetLocation);
            }
        }
    }
    // Identify the selected source or show how many groups lacked movement evidence.
    if (PatrolGroup.ObjectID > 0)
        PatrolSelectionEvidence = "verified_stored_patrol source=" $ SelectedEvidence;
    else
        PatrolSelectionEvidence = "no_verified_moving_patrol groups=" $ Scanned
            @ "unregistered_or_ineligible=" $ UnlistedPatrols
            @ "motion_unobserved=" $ UnobservedMotion
            @ "at_turn_start_tile=" $ AtTurnStart;
    PatrolSelectionEvidence $= GroupNotes;
    Reason = "current_known_contacts";
    return true;
}

// Evaluate the ENTIRE native-proposed route against a single current snapshot.
// A nonzero future horizon is UNKNOWN: stored patrol waypoints are not selected
// next-turn paths. Incomplete LOS/peeks or exhausted budget remain UNKNOWN.
static function int AssessRoute(XComGameState_Unit Soldier, const out array<TTile> Path,
    const out array<StateObjectReference> KnownUnits,
    const out array<StateObjectReference> KnownInteractives,
    bool bSnapshotComplete, string SnapshotReason, int HorizonAITurns,
    out int RemainingDetectors, out int RemainingTiles, out int RemainingLOS,
    out string Reason, optional bool bRequireFullPairBudget, optional out int RevealedContactSlot)
{
    local XComGameState_Unit Detector;
    local XComGameState_InteractiveObject Interactive;
    local GameRulesCache_VisibilityInfo Visibility;
    local StateObjectReference Ref;
    local vector TilePosition, DetectorPosition;
    local TTile Tile;
    local float SightRange, DetectRange, DistanceSq;
    local bool bIgnoresDistance, bLOS;
    local int Step, Index, Status;
    local array<PathPoint> Points;
    local PathPoint Point;

    RevealedContactSlot = 0;
    Reason = SnapshotReason;
    if (!bSnapshotComplete || Soldier == none || `XWORLD == none
        || `XCOMHISTORY == none || Path.Length < 2
        || HorizonAITurns < 0 || HorizonAITurns > 0)
    {
        if (HorizonAITurns > 0)
            Reason = "future_patrol_route_unselected";
        return -1;
    }
    // Native reachable paths start on the unit's occupied tile. That tile
    // has not been traversed; movement detection applies only to steps 1+.
    if (Path[0] != Soldier.TileLocation)
    {
        Reason = "path_start_unverified";
        return -1;
    }
    if (!SupportsAnchorVisibility(Soldier.UnitSize, 1))
    {
        Reason = "moving_unit_footprint_unverified";
        return -1;
    }
    if (RemainingDetectors <= 0 || RemainingTiles < Path.Length - 1 || RemainingLOS <= 0)
    {
        Reason = "decision_budget";
        return -1;
    }
    if (Soldier.IsConcealed()
        && `XCOMHISTORY.GetSingleGameStateObjectForClass(
            class'XComGameState_ChallengeData', true) == none)
    {
        class'X2PathSolver'.static.GetPathPointsFromPath(Soldier, Path, Points);
        if (Points.Length < 2 || Points.Length > 256)
        {
            Reason = "traversal_unknown";
            return -1;
        }
        foreach Points(Point)
        {
            if (class'APX_ConcealmentPlanner'.static.IsDestructiveTraversal(
                name(string(Point.Traversal))))
            {
                Reason = "destructive_traversal";
                return 1;
            }
        }
    }
    // Do not spend the remaining routine pair budget on a route that
    // cannot be fully inspected in the worst case. Shorter alternatives
    // may still fit. Existing destructive traversal evidence takes priority.
    if (bRequireFullPairBudget && !HasRoutinePairBudget(Path.Length - 1,
        KnownUnits.Length + KnownInteractives.Length, RemainingDetectors))
    {
        Reason = "detector_pair_budget";
        return -1;
    }
    Status = 0;
    for (Step = 1; Step < Path.Length; ++Step)
    {
        if (RemainingTiles <= 0)
        {
            Reason = "tile_budget";
            return -1;
        }
        --RemainingTiles;
        Tile = Path[Step];
        if (`XWORLD.IsTileOutOfRange(Tile))
        {
            Reason = "invalid_tile";
            return -1;
        }
        TilePosition = `XWORLD.GetPositionFromTileCoordinates(Tile);
        for (Index = 0; Index < KnownInteractives.Length; ++Index)
        {
            if (RemainingDetectors <= 0)
            {
                Reason = "detector_budget";
                return -1;
            }
            --RemainingDetectors;
            Ref = KnownInteractives[Index];
            Interactive = XComGameState_InteractiveObject(
                `XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
            if (Interactive == none)
            {
                Reason = "interactive_snapshot_changed";
                return -1;
            }
            if (Interactive.bRemovedFromPlay || Interactive.bHasBeenHacked
                || Interactive.DetectionRange <= 0.0)
                continue;
            DetectorPosition = `XWORLD.GetPositionFromTileCoordinates(Interactive.TileLocation);
            if (Soldier.IsConcealed()
                && VSizeSq(TilePosition - DetectorPosition) <= Square(Interactive.DetectionRange))
            {
                Reason = "interactive_detector";
                return 1;
            }
        }
        for (Index = 0; Index < KnownUnits.Length; ++Index)
        {
            if (RemainingDetectors <= 0)
            {
                Reason = "detector_budget";
                return -1;
            }
            --RemainingDetectors;
            Ref = KnownUnits[Index];
            Detector = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
            if (Detector == none || Detector.GetMyTemplate() == none)
            {
                Reason = "unit_snapshot_changed";
                return -1;
            }
            if (!Detector.IsAlive() || Detector.IsIncapacitated()
                || Detector.bRemovedFromPlay || Detector.GetMyTemplate().bIsCosmetic)
                continue;
            if (!Soldier.IsEnemyUnit(Detector) && !Detector.IsCivilian())
                continue;
            if (Soldier.IsConcealed() && !Soldier.UnitBreaksConcealment(Detector))
                continue;
            if (!Soldier.IsConcealed() && Detector.IsCivilian())
                continue;
            if (!SupportsAnchorVisibility(Soldier.UnitSize, Detector.UnitSize))
            {
                Reason = "detector_footprint_unverified";
                return -1;
            }
            DetectorPosition = `XWORLD.GetPositionFromTileCoordinates(Detector.TileLocation);
            DistanceSq = VSizeSq(TilePosition - DetectorPosition);
            SightRange = `METERSTOUNITS(Detector.GetVisibilityRadius());
            if (SightRange < 0.0)
            {
                Reason = "visibility_radius_unknown";
                return -1;
            }
            // Ignore-detection-distance never means unlimited basic sight.
            // Keep a two-tile buffer for peeks, then check native LOS distance.
            if (DistanceSq > Square(SightRange + 200.0))
                continue;
            if (Soldier.IsConcealed())
            {
                DetectRange = Soldier.GetConcealmentDetectionDistance(Detector);
                bIgnoresDistance = Detector.DoesUnitBreaksConcealmentIgnoringDistance();
                // Keep peek/geometry uncertainty near a known detector.
                if (!bIgnoresDistance && DistanceSq > Square(DetectRange + 200.0))
                    continue;
            }
            if (RemainingLOS <= 0)
            {
                Reason = "los_budget";
                return -1;
            }
            --RemainingLOS;
            bLOS = `XWORLD.CanSeeTileToTile(Detector.TileLocation, Tile, Visibility);
            if (!bLOS)
            {
                // A geometric false does not prove absence of gameplay peek LOS.
                Status = CombineRouteStatus(Status, -1);
                Reason = "native_peek_unverified";
                continue;
            }
            if (!Soldier.IsConcealed())
            {
                RevealedContactSlot = Index + 1; // Slot in the shared decision snapshot, not an enemy ID.
                Reason = "revealed_native_geometry_los";
                return 1;
            }
            if (Visibility.DefaultTargetDist > Square(SightRange))
            {
                // A geometry ray near a sight edge is not proof that the
                // game's directional/basic visibility would trigger.
                Status = CombineRouteStatus(Status, -1);
                Reason = "native_sight_edge_unverified";
                continue;
            }
            // Full native LOS gives a squared distance that accounts for
            // the actual sampled target tile. Static directional cover does
            // not protect a SOLDIER who is moving into detection range.
            if (ConcealedContactPossible(true, false, false,
                Visibility.DefaultTargetDist, SightRange, DetectRange,
                bIgnoresDistance))
            {
                Reason = "moving_soldier_detection";
                return 1;
            }
        }
    }
    if (Status == 0)
        Reason = "clear_current_snapshot_only";
    return Status;
}

/** Resolve the unit's current group with reciprocal roster membership. */
static function XComGameState_AIGroup VerifiedMeleeContactGroup(
    XComGameState_Unit UnitState, int HistoryIndex)
{
    local XComGameState_AIGroup Group;

    if (UnitState == none || UnitState.GroupMembershipID <= 0 || `XCOMHISTORY == none)
        return none;
    Group = XComGameState_AIGroup(`XCOMHISTORY.GetGameStateForObjectID(
        UnitState.GroupMembershipID, eReturnType_Reference, HistoryIndex));
    if (Group == none || Group.bRemoved || Group.ObjectID != UnitState.GroupMembershipID
        || Group.m_arrMembers.Length == 0 || Group.m_arrMembers.Length > 24
        || Group.m_arrMembers.Find('ObjectID', UnitState.ObjectID) == INDEX_NONE)
        return none;
    return Group;
}

/** Classify a quiet patrol only at the current decision. A partial roster,
 * activation or pending scatter is not evidence of a dormant group.
 */
static function bool IdleSweepGroup(XComGameState_Unit Enemy, int HistoryIndex)
{
    local XComGameState_AIGroup Group;
    local StateObjectReference Member;
    local XComGameState_Unit UnitState;

    Group = VerifiedMeleeContactGroup(Enemy, HistoryIndex);
    if (Group == none || Group.bProcessedScamper || Group.bPendingScamper
        || HistoryIndex != `XCOMHISTORY.GetCurrentHistoryIndex())
        return false;
    foreach Group.m_arrMembers(Member)
    {
        UnitState = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Member.ObjectID));
        if (UnitState == none || UnitState.GroupMembershipID != Group.ObjectID || UnitState.bRemoved)
            return false;
    }
    return !Group.IsEngaged();
}

/** An unseen additional group needs a nonempty roster of positive references.
 * ObservedMemberID is zero unless a positive roster ID appears in the current
 * visibility or recent contact records.
 */
static function bool IsUnseenMeleeContactGroup(XComGameState_AIGroup Group,
    int TargetGroupID, const out array<StateObjectReference> VisibleEnemies,
    const out array<int> ObservedUnits, optional out int ObservedMemberID)
{
    local StateObjectReference Member;
    local bool bCompleteRoster;

    ObservedMemberID = 0;
    if (Group == none || Group.ObjectID == TargetGroupID)
        return false;
    bCompleteRoster = Group.m_arrMembers.Length > 0;
    foreach Group.m_arrMembers(Member)
    {
        if (Member.ObjectID <= 0)
        {
            bCompleteRoster = false;
            continue;
        }
        if (VisibleEnemies.Find('ObjectID', Member.ObjectID) != INDEX_NONE
            || ObservedUnits.Find(Member.ObjectID) != INDEX_NONE)
        {
            ObservedMemberID = Member.ObjectID;
            return false;
        }
    }
    return bCompleteRoster;
}

/** Recognize positive native geometry inside the detector's current sight.
 * A failed ray supplies no positive evidence. Charge only actual native rays.
 */
static function bool HasMeleeContactGeometry(XComGameState_Unit Soldier,
    XComGameState_Unit Detector, TTile Tile, out int RemainingLOS)
{
    local TTile DetectorTile;
    local GameRulesCache_VisibilityInfo Visibility;
    local float SightRange, DetectionRange;
    local bool bConcealed, bIgnoreDistance;

    if (RemainingLOS <= 0 || !SupportsAnchorVisibility(Soldier.UnitSize, Detector.UnitSize))
        return false;
    DetectorTile = Detector.TileLocation;
    if (`XWORLD.IsTileOutOfRange(Tile) || `XWORLD.IsTileOutOfRange(DetectorTile))
        return false;
    SightRange = `METERSTOUNITS(Detector.GetVisibilityRadius());
    if (SightRange <= 0.0 || VSizeSq(`XWORLD.GetPositionFromTileCoordinates(Tile)
        - `XWORLD.GetPositionFromTileCoordinates(DetectorTile)) > Square(SightRange + 200.0))
        return false;
    bConcealed = Soldier.IsConcealed();
    if (bConcealed)
    {
        if (!Soldier.UnitBreaksConcealment(Detector))
            return false;
        DetectionRange = Soldier.GetConcealmentDetectionDistance(Detector);
        bIgnoreDistance = Detector.DoesUnitBreaksConcealmentIgnoringDistance();
        if (!bIgnoreDistance && DetectionRange <= 0.0)
            return false;
    }
    --RemainingLOS;
    if (!`XWORLD.CanSeeTileToTile(DetectorTile, Tile, Visibility)
        || Visibility.DefaultTargetDist < 0.0 || Visibility.DefaultTargetDist > Square(SightRange))
        return false;
    return !bConcealed || ConcealedContactPossible(true, false, false,
        Visibility.DefaultTargetDist, SightRange, DetectionRange, bIgnoreDistance);
}

/** Sample a route already flagged by AssessRoute. Preserve its first
 * positive witness even if the remaining tile allowance is zero. Inspect
 * the stop first, then intermediate tiles. Return false on partial coverage,
 * retaining up to four distinct positive IDs. Never certify a clear path.
 */
static function bool CollectOpeningThreats(XComGameState_Unit Soldier, const out array<TTile> Path,
    const out array<StateObjectReference> Contacts, int Slot, out int RemainingChecks,
    out int RemainingTiles, out int RemainingLOS, out array<StateObjectReference> Threats)
{
    local StateObjectReference Ref;
    local XComGameState_Unit Detector;
    local TTile Tile;
    local int Step;
    local bool bPartial;

    Threats.Length = 0;
    if (!class'APX_FullIntel'.default.EnableFullIntel || Slot <= 0 || Slot > Contacts.Length
        || Contacts.Length > 64 || Path.Length < 2)
        return false;
    Detector = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Contacts[Slot - 1].ObjectID));
    if (Detector == none || Detector.GetMyTemplate() == none || Detector.GetMyTemplate().bIsCosmetic
        || !Detector.IsAlive() || Detector.IsIncapacitated() || Detector.bRemoved
        || Detector.bRemovedFromPlay || Detector.IsCivilian() || !Soldier.IsEnemyUnit(Detector))
        return false;
    Threats.AddItem(Contacts[Slot - 1]);
    for (Step = 1; Step < Path.Length; ++Step)
    {
        if (Threats.Length == Contacts.Length)
            return true;
        if (RemainingTiles <= 0 || Step > 12)
            return false;
        --RemainingTiles;
        Tile = Path[Step - 1];
        if (Step == 1)
            Tile = Path[Path.Length - 1];
        foreach Contacts(Ref)
        {
            if (Threats.Find('ObjectID', Ref.ObjectID) != INDEX_NONE)
                continue;
            if (RemainingChecks <= 0 || RemainingLOS <= 0 || Threats.Length >= 4)
                return false;
            --RemainingChecks;
            Detector = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
            if (Detector == none || Detector.GetMyTemplate() == none)
            {
                bPartial = true;
                continue;
            }
            if (!Detector.IsAlive() || Detector.IsIncapacitated() || Detector.bRemoved
                || Detector.bRemovedFromPlay || Detector.IsCivilian() || Detector.GetMyTemplate().bIsCosmetic
                || !Soldier.IsEnemyUnit(Detector))
                continue;
            if (!SupportsAnchorVisibility(Soldier.UnitSize, Detector.UnitSize)
                || `XWORLD.IsTileOutOfRange(Detector.TileLocation) || Detector.GetVisibilityRadius() <= 0.0)
                bPartial = true;
            else if (HasMeleeContactGeometry(Soldier, Detector, Tile, RemainingLOS))
                Threats.AddItem(Ref);
        }
    }
    return !bPartial;
}

/** Filter the existing current detector snapshot without scanning AI groups.
 * Each entry consumes one shared pair check, including the origin comparison.
 * Only a confirmed observation can add evidence for an excluded group.
 */
static function CollectNewMeleeDetectors(XComGameState_Unit Soldier, int TargetGroupID,
    const out array<StateObjectReference> KnownUnits,
    const out array<StateObjectReference> VisibleEnemies, const out array<int> ObservedUnits, int HistoryIndex,
    out int RemainingDetectors, out int RemainingLOS, out array<XComGameState_Unit> Detectors,
    optional out string Evidence)
{
    local StateObjectReference Ref;
    local XComGameState_Unit Detector;
    local XComGameState_AIGroup Group;
    local int ObservedMemberID;

    Detectors.Length = 0;
    foreach KnownUnits(Ref)
    {
        if (RemainingDetectors <= 0 || RemainingLOS <= 0)
            return;
        --RemainingDetectors;
        if (Ref.ObjectID <= 0)
            continue;
        Detector = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(
            Ref.ObjectID, eReturnType_Reference, HistoryIndex));
        if (Detector == none || Detector.ObjectID != Ref.ObjectID || Detector.bRemoved
            || Detector.bRemovedFromPlay || !Detector.IsAlive() || Detector.IsIncapacitated()
            || Detector.IsCivilian() || !Soldier.IsEnemyUnit(Detector)
            || Detector.GetMyTemplate() == none || Detector.GetMyTemplate().bIsCosmetic)
            continue;
        Group = VerifiedMeleeContactGroup(Detector, HistoryIndex);
        if (Group == none)
            continue;
        if (!IsUnseenMeleeContactGroup(Group, TargetGroupID, VisibleEnemies, ObservedUnits, ObservedMemberID))
        {
            if (ObservedMemberID > 0)
                Evidence = "already_observed_contact";
            continue;
        }
        if (!HasMeleeContactGeometry(Soldier, Detector, Soldier.TileLocation, RemainingLOS)
            && RemainingLOS > 0)
            Detectors.AddItem(Detector);
    }
}

/** Return direct sight (2) or an exposed stop within one ordinary enemy move (1).
 * The second case is a possibility, never proof of patrol motion or activation.
 */
static function int SecondContactRay(XComGameState_Unit Detector, TTile Tile,
    bool bAllowApproach, out int RemainingLOS)
{
    local GameRulesCache_VisibilityInfo Visibility;
    local float Sight, Reach, Mobility;

    if (RemainingLOS <= 0 || Detector.GetCurrentStat(eStat_AlertLevel) >= `ALERT_LEVEL_RED
        || !SupportsAnchorVisibility(1, Detector.UnitSize)
        || `XWORLD.IsTileOutOfRange(Tile) || `XWORLD.IsTileOutOfRange(Detector.TileLocation))
        return 0;
    Sight = `METERSTOUNITS(Detector.GetVisibilityRadius());
    Reach = Sight;
    if (bAllowApproach)
    {
        Mobility = FMax(0.0, Detector.GetCurrentStat(eStat_Mobility));
        Reach += `METERSTOUNITS(Mobility);
    }
    if (Sight <= 0.0)
        return 0;
    --RemainingLOS;
    if (!`XWORLD.CanSeeTileToTile(Detector.TileLocation, Tile, Visibility)
        || Visibility.DefaultTargetDist < 0.0 || Visibility.DefaultTargetDist > Square(Reach))
        return 0;
    if (Visibility.DefaultTargetDist <= Square(Sight))
        return 2;
    return 1;
}

/** Lower only an ordinary low-value combat approach. Compare the projected
 * endpoint with staying put. A real immediate crossing also counts mid-path.
 */
static function float ScoreSecondContact(XComGameState_Unit Soldier, const out array<TTile> Path,
    float Score, bool bUrgent, const out array<StateObjectReference> KnownUnits,
    const out array<StateObjectReference> VisibleEnemies, const out array<int> ObservedUnits,
    int HistoryIndex, out int RemainingDetectors, out int RemainingTiles, out int RemainingLOS,
    out string Detail)
{
    local array<XComGameState_Unit> Detectors;
    local XComGameState_Unit Detector;
    local int Step, Exposure;
    local string Evidence;

    Detail = "";
    if (bUrgent || Score <= 2.0 || Score > 30.0 || Soldier == none || Soldier.UnitSize != 1
        || Soldier.IsConcealed() || Soldier.GetCurrentStat(eStat_HP) <= 1
        || !class'APX_FullIntel'.default.EnableFullIntel || `XWORLD == none || `XCOMHISTORY == none
        || `XCOMHISTORY.GetCurrentHistoryIndex() != HistoryIndex
        || `XCOMHISTORY.GetGameStateForObjectID(Soldier.ObjectID) != Soldier
        || Path.Length < 2 || Path.Length > 32 || Path[0] != Soldier.TileLocation
        || VisibleEnemies.Length == 0 || VisibleEnemies.Length > 64 || ObservedUnits.Length > 128
        || RemainingTiles < Path.Length - 1 || RemainingLOS < 1
        || !HasRoutinePairBudget(Path.Length, KnownUnits.Length, RemainingDetectors))
        return Score;
    CollectNewMeleeDetectors(Soldier, 0, KnownUnits, VisibleEnemies, ObservedUnits,
        HistoryIndex, RemainingDetectors, RemainingLOS, Detectors, Evidence);
    for (Step = 1; Step < Path.Length; ++Step)
    {
        --RemainingTiles;
        foreach Detectors(Detector)
        {
            --RemainingDetectors;
            Exposure = SecondContactRay(Detector, Path[Step], Step == Path.Length - 1, RemainingLOS);
            if (Exposure == 1 && (RemainingLOS <= 0
                || SecondContactRay(Detector, Soldier.TileLocation, true, RemainingLOS) > 0))
                continue;
            if (Exposure > 0 && `XCOMHISTORY.GetCurrentHistoryIndex() == HistoryIndex)
            {
                Detail = "unit=" $ Soldier.ObjectID @ "history=" $ HistoryIndex
                    @ "group=" $ Detector.GroupMembershipID @ "detector=" $ Detector.ObjectID
                    @ "step=" $ Step @ "sight_or_approach=" $ Exposure @ "prior=" $ Score;
                return 2.0;
            }
        }
    }
    return Score;
}

/** Return the group ID supported by new geometry along the validated native
 * melee path. Zero leaves contact unconfirmed. Already observed contacts,
 * including arrivals during the opposing turn, are outside this surcharge.
 */
static function int FindAdditionalMeleeContact(XComGameState_Unit Soldier,
    XComGameState_Unit Target, const out array<TTile> Path,
    const out array<StateObjectReference> KnownUnits,
    const out array<StateObjectReference> VisibleEnemies, const out array<int> ObservedUnits, int HistoryIndex,
    out int RemainingDetectors, out int RemainingTiles, out int RemainingLOS, optional out string Evidence)
{
    local XComGameStateHistory History;
    local XComGameState_AIGroup TargetGroup;
    local array<XComGameState_Unit> Detectors;
    local XComGameState_Unit Detector;
    local TTile Tile;
    local int Step;

    Evidence = "contact_unconfirmed";
    History = `XCOMHISTORY;
    if (Soldier == none || Target == none || History == none || `XWORLD == none
        || !class'APX_FullIntel'.default.EnableFullIntel || History.GetCurrentHistoryIndex() != HistoryIndex
        || History.GetGameStateForObjectID(Soldier.ObjectID) != Soldier
        || History.GetGameStateForObjectID(Target.ObjectID) != Target
        || VisibleEnemies.Length > 64 || ObservedUnits.Length > 128
        || VisibleEnemies.Find('ObjectID', Target.ObjectID) == INDEX_NONE
        || RemainingLOS <= 0 || Path.Length < 2 || Path.Length > 32 || RemainingTiles < Path.Length - 1
        || Path[0] != Soldier.TileLocation
        || !HasRoutinePairBudget(Path.Length, KnownUnits.Length, RemainingDetectors))
        return 0;
    TargetGroup = VerifiedMeleeContactGroup(Target, HistoryIndex);
    if (TargetGroup == none)
        return 0;
    CollectNewMeleeDetectors(Soldier, TargetGroup.ObjectID, KnownUnits, VisibleEnemies,
        ObservedUnits, HistoryIndex, RemainingDetectors, RemainingLOS, Detectors, Evidence);
    if (Detectors.Length == 0)
        return 0;
    Evidence = "contact_unconfirmed";
    for (Step = 1; Step < Path.Length; ++Step)
    {
        --RemainingTiles;
        Tile = Path[Step];
        foreach Detectors(Detector)
        {
            if (RemainingDetectors <= 0 || RemainingLOS <= 0)
                return 0;
            --RemainingDetectors;
            if (HasMeleeContactGeometry(Soldier, Detector, Tile, RemainingLOS)
                && History == `XCOMHISTORY && History.GetCurrentHistoryIndex() == HistoryIndex)
            {
                Evidence = "new_route_contact";
                return Detector.GroupMembershipID;
            }
        }
    }
    return 0;
}

/** Sum the template-based threat of unique, verified members of this contact
 * present in the authorized snapshot. Unavailable members leave partial coverage.
 */
static function float ReadMeleeGroupStrength(XComGameState_Unit Soldier, int GroupID,
    const out array<StateObjectReference> KnownUnits, int HistoryIndex,
    out int VerifiedMembers, out int RosterSize)
{
    local XComGameStateHistory History;
    local XComGameState_AIGroup Group;
    local XComGameState_Unit Member;
    local StateObjectReference Ref;
    local array<int> SeenMembers;
    local float Strength;

    VerifiedMembers = 0;
    RosterSize = 0;
    History = `XCOMHISTORY;
    if (Soldier == none || GroupID <= 0 || KnownUnits.Length > 64 || History == none
        || History.GetCurrentHistoryIndex() != HistoryIndex)
        return 0.0;
    Group = XComGameState_AIGroup(History.GetGameStateForObjectID(GroupID, eReturnType_Reference, HistoryIndex));
    if (Group == none || Group.bRemoved || Group.ObjectID != GroupID
        || Group.m_arrMembers.Length < 1 || Group.m_arrMembers.Length > 24)
        return 0.0;
    RosterSize = Group.m_arrMembers.Length;
    foreach Group.m_arrMembers(Ref)
    {
        if (Ref.ObjectID <= 0 || SeenMembers.Find(Ref.ObjectID) != INDEX_NONE
            || KnownUnits.Find('ObjectID', Ref.ObjectID) == INDEX_NONE)
            continue;
        SeenMembers.AddItem(Ref.ObjectID);
        Member = XComGameState_Unit(History.GetGameStateForObjectID(Ref.ObjectID, eReturnType_Reference, HistoryIndex));
        if (Member == none || Member.ObjectID != Ref.ObjectID || Member.GroupMembershipID != GroupID
            || !Member.IsAlive() || Member.IsIncapacitated() || Member.bRemoved || Member.bRemovedFromPlay
            || Member.IsCivilian() || Member.GetMyTemplate() == none || Member.GetMyTemplate().bIsCosmetic
            || !Soldier.IsEnemyUnit(Member))
            continue;
        ++VerifiedMembers;
        Strength += class'APX_EnemyKnowledge'.static.TargetThreat(Member, true);
    }
    if (History != `XCOMHISTORY || History.GetCurrentHistoryIndex() != HistoryIndex)
    {
        VerifiedMembers = 0;
        return 0.0;
    }
    return Strength;
}

/** Recognize completed approach already witnessed by the patrol snapshot.
 * This records past movement and never discounts confirmed path exposure.
 */
static function bool WasMeleeGroupApproaching(XComGameState_Unit Soldier, int GroupID,
    int VerifiedPatrolGroupID, int HistoryIndex)
{
    local XComGameState_AIGroup Group;
    local XComGameState_Unit Leader;

    if (Soldier == none || GroupID <= 0 || GroupID != VerifiedPatrolGroupID
        || `XCOMHISTORY == none || `XWORLD == none || `XCOMHISTORY.GetCurrentHistoryIndex() != HistoryIndex)
        return false;
    Group = XComGameState_AIGroup(`XCOMHISTORY.GetGameStateForObjectID(GroupID, eReturnType_Reference, HistoryIndex));
    if (Group == none || Group.bRemoved || Group.m_arrMembers.Length == 0)
        return false;
    Leader = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(
        Group.m_arrMembers[0].ObjectID, eReturnType_Reference, HistoryIndex));
    return Leader != none && Leader.GroupMembershipID == GroupID
        && !`XWORLD.IsTileOutOfRange(Leader.TurnStartLocation) && !`XWORLD.IsTileOutOfRange(Leader.TileLocation)
        && class'APX_MissionPlanner'.static.TileDistance(Soldier.TileLocation, Leader.TurnStartLocation)
            - class'APX_MissionPlanner'.static.TileDistance(Soldier.TileLocation, Leader.TileLocation) >= 1.0;
}

/** Qualify current geometry at one position. A successful native sample
 * distinguishes occlusion from an unavailable or peek-only preview.
 * The result estimates a direct reaction lane and grants no future target.
 */
private static function int ReadRoutineReactionLane(XComGameState_Unit Soldier,
    XComGameState_Unit Enemy, TTile Position, int HistoryIndex,
    float MinRange, float MaxRange, out int RemainingLOS)
{
    local GameRulesCache_VisibilityInfo Visibility;

    if (`XWORLD.IsTileOutOfRange(Enemy.TileLocation))
        return -1;
    if (!class'Helpers'.static.IsUnitInRangeFromLocations(
        Soldier, Enemy, Position, Enemy.TileLocation, MinRange, MaxRange))
        return 0;
    if (RemainingLOS <= 0 || !SupportsAnchorVisibility(Soldier.UnitSize, Enemy.UnitSize))
        return -1;
    --RemainingLOS;
    Visibility.SourceID = Soldier.ObjectID;
    Visibility.TargetID = Enemy.ObjectID;
    if (!`TACTICALRULES.VisibilityMgr.GetVisibilityInfoFromRemoteLocation(
        Soldier.ObjectID, Position, Enemy.ObjectID, Visibility, HistoryIndex)
        || Visibility.bBeyondSightRadius)
        return -1;
    if (!Visibility.bClearLOS)
        return 0;
    if (!Visibility.bVisibleDefaultToDefault || Visibility.DefaultTargetDist < 0.0)
        return -1;
    return 1;
}

/** Collect distinct groups with direct lanes at this tile, and count the
 * unprotected lines after concealment breaks. Partial inputs cannot certify
 * that a position leaves fewer groups. The caller budgets one check per ref.
 */
private static function bool ReadRoutineReactionGroups(XComGameState_Unit Soldier, TTile Position,
    const out array<StateObjectReference> KnownUnits, int HistoryIndex,
    float MinRange, float MaxRange, out int RemainingDetectors, out int RemainingLOS,
    out array<int> Groups, out int UncoveredLanes)
{
    local StateObjectReference Ref;
    local XComGameState_Unit Enemy;
    local XComGameState_AIGroup Group;
    local float CoverAngle;
    local int Lane;
    local vector PositionWorld, EnemyWorld;

    Groups.Length = 0;
    UncoveredLanes = 0;
    PositionWorld = `XWORLD.GetPositionFromTileCoordinates(Position);
    foreach KnownUnits(Ref)
    {
        --RemainingDetectors;
        if (Ref.ObjectID <= 0)
            return false;
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(
            Ref.ObjectID, eReturnType_Reference, HistoryIndex));
        if (Enemy == none || Ref.ObjectID != Enemy.ObjectID)
            return false;
        if (!Enemy.IsAlive() || Enemy.IsIncapacitated() || Enemy.bRemoved || Enemy.bRemovedFromPlay
            || Enemy.IsCivilian() || !Soldier.IsEnemyUnit(Enemy)
            || class'APX_CombatPlanner'.static.IsReclaimableControlledSquadmate(Soldier, Enemy))
            continue;
        Lane = ReadRoutineReactionLane(Soldier, Enemy, Position, HistoryIndex,
            MinRange, MaxRange, RemainingLOS);
        if (Lane < 0)
            return false;
        if (Lane == 0)
            continue;
        Group = VerifiedMeleeContactGroup(Enemy, HistoryIndex);
        if (Group == none)
            return false;
        if (Groups.Find(Group.ObjectID) == INDEX_NONE)
            Groups.AddItem(Group.ObjectID);
        EnemyWorld = `XWORLD.GetPositionFromTileCoordinates(Enemy.TileLocation);
        if (!Soldier.CanTakeCover()
            || `XWORLD.GetCoverTypeForTarget(EnemyWorld, PositionWorld, CoverAngle) == CT_None)
            ++UncoveredLanes;
    }
    return true;
}

/** Return 0 for no direct line, a positive ID for exactly one covered group,
 * or -1 for ambiguous, exposed or multiple groups. Use the same native range
 * and visibility samples as the ordinary position comparison. No future target
 * is manufactured. The caller shares its decision's pair and LOS budgets.
 */
static function int RepeatLaneGroup(XComGameState_Unit Soldier, XComGameState_Ability Shot,
    TTile Position, int HistoryIndex, const out array<StateObjectReference> KnownUnits,
    out int RemainingDetectors, out int RemainingLOS)
{
    local array<int> Groups;
    local int Uncovered;
    local float MinRange, MaxRange, Sight;

    if (Soldier == none || Shot == none || `XCOMHISTORY == none
        || `XCOMHISTORY.GetCurrentHistoryIndex() != HistoryIndex || `XWORLD == none
        || `XWORLD.IsTileOutOfRange(Position) || `TACTICALRULES == none
        || `TACTICALRULES.VisibilityMgr == none || !class'APX_FullIntel'.default.EnableFullIntel
        || KnownUnits.Length == 0 || !HasRoutinePairBudget(1, KnownUnits.Length, RemainingDetectors)
        || RemainingLOS <= 0)
        return -1;
    Shot.GetValidWeaponRange(MinRange, MaxRange);
    Sight = `METERSTOUNITS(Soldier.GetVisibilityRadius());
    if (MaxRange <= 0.0)
        MaxRange = Sight;
    MaxRange = FMin(MaxRange, Sight);
    if (MinRange < 0.0 || MaxRange <= MinRange
        || !ReadRoutineReactionGroups(Soldier, Position, KnownUnits, HistoryIndex,
            MinRange, MaxRange, RemainingDetectors, RemainingLOS, Groups, Uncovered)
        || Groups.Length > 1 || Uncovered > 0)
        return -1;
    if (Groups.Length == 0)
        return 0;
    return Groups[0];
}

/** Separate the one intended group from OTHER detectors for a revealed move.
 * No contact may be excluded under concealment. In combat at least one member
 * must already be squad visible. A new group during contact loss is not a match.
 * The full, unfiltered enemy list still supplies exposure and explosive risk.
 */
static function bool RepeatRouteDetectors(XComGameState_Unit Soldier, int LaneGroup, int HistoryIndex,
    bool bCombat, const out array<StateObjectReference> Immediate,
    const out array<StateObjectReference> KnownUnits, out array<StateObjectReference> OtherDetectors,
    out int RemainingDetectors)
{
    local StateObjectReference Ref;
    local XComGameState_Unit Enemy;
    local XComGameState_AIGroup Group;
    local bool bMemberVisible, bConcealed;

    OtherDetectors.Length = 0;
    if (LaneGroup <= 0 || Immediate.Length > 64 || KnownUnits.Length == 0
        || !HasRoutinePairBudget(1, KnownUnits.Length, RemainingDetectors))
        return false;
    bConcealed = Soldier.IsConcealed();
    foreach KnownUnits(Ref)
    {
        --RemainingDetectors;
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(
            Ref.ObjectID, eReturnType_Reference, HistoryIndex));
        if (Enemy == none || Enemy.ObjectID != Ref.ObjectID)
            return false;
        if (Enemy.GroupMembershipID == LaneGroup && !Enemy.IsCivilian() && Soldier.IsEnemyUnit(Enemy))
        {
            Group = VerifiedMeleeContactGroup(Enemy, HistoryIndex);
            if (Group == none)
                return false;
            if (Immediate.Find('ObjectID', Ref.ObjectID) != INDEX_NONE)
                bMemberVisible = true;
            if (!bConcealed)
                continue;
        }
        OtherDetectors.AddItem(Ref);
    }
    return bMemberVisible || (!bCombat && Immediate.Length == 0);
}

/** Resolve one installed shot backed by a reserve or a legal arm offer.
 * Neither case certifies a future trigger against a hypothetical tile.
 */
private static function XComGameState_Ability PartnerReaction(XComGameState_Unit Partner)
{
    local AvailableAction Arm;
    local int Slot, PointCost;
    local StateObjectReference Ref;
    local XComGameState_Ability Ability;

    if (class'APX_SquadPlanner'.static.HasReadyOpeningOverwatch(Partner)
        && class'APX_SquadPlanner'.static.HasAffordableOpeningReaction(Partner, 'OverwatchShot'))
    {
        Ref = Partner.FindAbility('OverwatchShot');
        return XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
    }
    if (!class'APX_SquadPlanner'.static.FindOverwatch(Partner, Arm, Slot, PointCost))
        return none;
    Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Arm.AbilityObjectRef.ObjectID));
    return class'APX_CombatPlanner'.static.ResolveStockReactionShot(Partner, Ability);
}

/** Restrict forecasts to a loaded, simple direct reaction and native range. */
private static function float SharedSight(XComGameState_Unit Soldier, XComGameState_Ability Shot)
{
    local float MinRange, MaxRange, Sight;

    if (Shot == none || Shot.OwnerStateObject.ObjectID != Soldier.ObjectID
        || !class'APX_SquadPlanner'.static.HasAmbushShotAmmo(Soldier, Shot)
        || Shot.GetMyTemplate().AbilityTargetStyle == none
        || Shot.GetMyTemplate().AbilityTargetStyle.Class != class'X2AbilityTarget_Single')
        return 0.0;
    Shot.GetValidWeaponRange(MinRange, MaxRange);
    if (MinRange > 0.0)
        return 0.0;
    Sight = `METERSTOUNITS(Soldier.GetVisibilityRadius());
    if (MaxRange > 0.0)
        Sight = FMin(Sight, MaxRange);
    return Sight;
}

/** One geometric estimate from a shooter to the same possible approach tile. */
private static function bool SharedRay(TTile Position, TTile Sample, float Sight)
{
    local GameRulesCache_VisibilityInfo Visibility;

    return `XWORLD.CanSeeTileToTile(Position, Sample, Visibility)
        && Visibility.DefaultTargetDist >= 0.0 && Visibility.DefaultTargetDist <= Square(Sight);
}

/** Project only onto the current map. Use the same reached-distance
 * exclusion and world-edge clamp as the SDK for a zone corner. A clamped
 * duplicate contributes just one sample, regardless of iteration order.
 */
private static function bool AddCandidatePoint(vector Candidate, vector Center,
    float ReachedSq, out array<TTile> Choices)
{
    local TTile Tile, Existing;

    if (!class'APX_PatrolKnowledge'.static.FiniteWaypointCoordinate(Candidate.X)
        || !class'APX_PatrolKnowledge'.static.FiniteWaypointCoordinate(Candidate.Y)
        || !class'APX_PatrolKnowledge'.static.FiniteWaypointCoordinate(Candidate.Z)
        || VSizeSq(Candidate - Center) < ReachedSq)
        return false;
    Tile = `XWORLD.GetTileCoordinatesFromPosition(Candidate);
    if (`XWORLD.IsTileOutOfRange(Tile))
        `XWORLD.ClampTile(Tile);
    if (`XWORLD.IsTileOutOfRange(Tile))
        return false;
    foreach Choices(Existing)
    {
        if (Existing == Tile)
            return false;
    }
    Choices.AddItem(Tile);
    return true;
}

/** Include the stored target only on the owning AI clock. It can differ
 * from newly computed zone corners when XCOM has moved during the turn.
 */
private static function bool HasRecentDestination(XComGameState_AIGroup Group, int OwnerID)
{
    local XComGameState_AIPlayerData Data;
    local int Visited;

    if (OwnerID <= 0 || Group.TurnCountForLastDestination <= 0)
        return false;
    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_AIPlayerData', Data)
    {
        ++Visited;
        if (Visited > 8)
            return false;
        if (Data.m_iPlayerObjectID == OwnerID)
            return Data.StatsData.TurnCount >= Group.TurnCountForLastDestination
                && Data.StatsData.TurnCount - Group.TurnCountForLastDestination <= Group.MAX_TURNS_BETWEEN_DESTINATIONS;
    }
    return false;
}

/** Build hypotheses from public state and the native encounter geometry.
 * Never call the AI navigation update, destination selection or path builder.
 * The current player position is not the fixed spawn location.
 */
private static function string PatrolCandidates(XComGameState_AIGroup Group, int HistoryIndex, int OwnerID,
    out array<TTile> Choices)
{
    local XComGameState_BattleData Battle;
    local XComAISpawnManager Spawn;
    local EncounterZone Zone;
    local vector Center, Corner, SideA, SideB, SquadPosition, Objective, Intercept;
    local TTile Midpoint, StoredTile;
    local vector Stored;
    local float RadiusSq;

    Choices.Length = 0;
    Spawn = `SPAWNMGR;
    if (Spawn == none || Group == none || Group.bRemoved || Group.m_arrMembers.Length > 24
        || !Group.GetUnitMidpoint(Midpoint, HistoryIndex) || `XWORLD.IsTileOutOfRange(Midpoint))
        return "missing_group";
    Battle = XComGameState_BattleData(`XCOMHISTORY.GetSingleGameStateObjectForClass(class'XComGameState_BattleData'));
    if (Battle == none)
        return "missing_battle";
    Center = `XWORLD.GetPositionFromTileCoordinates(Midpoint);
    Objective = Battle.MapData.ObjectiveLocation;
    RadiusSq = FMax(0.0, Group.DESTINATION_REACHED_SIZE_SQ);
    // An intercept can take precedence over a scripted objective redirect.
    // The test for crossing the line of play updates AI navigation, so retain
    // both possibilities without asking the navigator to decide.
    if (!Battle.bKismetDisabledInterceptMovement)
    {
        if (!Group.GetNearestEnemyLocation(Center, Intercept))
            Intercept = Objective;
        AddCandidatePoint(Intercept, Center, 0.0, Choices);
    }
    if (Group.bInterceptObjectiveLocation)
    {
        AddCandidatePoint(Objective, Center, 0.0, Choices);
        return "objective_possible";
    }
    Stored = Group.CurrentTargetLocation;
    if (HasRecentDestination(Group, OwnerID)
        && class'APX_PatrolKnowledge'.static.FiniteWaypointCoordinate(Stored.X)
        && class'APX_PatrolKnowledge'.static.FiniteWaypointCoordinate(Stored.Y)
        && class'APX_PatrolKnowledge'.static.FiniteWaypointCoordinate(Stored.Z))
    {
        StoredTile = `XWORLD.GetTileCoordinatesFromPosition(Stored);
        if (!`XWORLD.IsTileOutOfRange(StoredTile))
            AddCandidatePoint(Stored, Center, RadiusSq, Choices);
    }
    SquadPosition = Spawn.GetCurrentXComLocation();
    Zone = Spawn.BuildEncounterZone(Objective, SquadPosition,
        Group.MyEncounterZoneDepth, Group.MyEncounterZoneWidth, Group.MyEncounterZoneOffsetFromLOP,
        Group.MyEncounterZoneOffsetAlongLOP, Group.MyEncounterZoneVolumeTag);
    Corner = Spawn.CastVector(Zone.Origin);
    Corner.Z = Center.Z;
    SideA = Spawn.CastVector(Zone.SideA);
    SideB = Spawn.CastVector(Zone.SideB);
    if (VSizeSq(SideA) > 0.0 && VSizeSq(SideB) > 0.0)
    {
        AddCandidatePoint(Corner, Center, RadiusSq, Choices);
        AddCandidatePoint(Corner + SideA, Center, RadiusSq, Choices);
        AddCandidatePoint(Corner + SideA + SideB, Center, RadiusSq, Choices);
        AddCandidatePoint(Corner + SideB, Center, RadiusSq, Choices);
    }
    return "possible_zone";
}

/** Stop at the sampled point if it is closer than one ordinary move. */
private static function TTile ProjectApproach(vector Origin, TTile Toward, float Advance)
{
    local vector Offset;

    Offset = `XWORLD.GetPositionFromTileCoordinates(Toward) - Origin;
    if (VSizeSq(Offset) <= Square(Advance))
        return Toward;
    Offset = Origin + Normal(Offset) * Advance;
    return `XWORLD.GetTileCoordinatesFromPosition(Offset);
}

/** Select distinct local, revealed supporters with funded contact options.
 * Each ray is bounded by the range of its actual equipped reaction.
 */
private static function bool LanePartners(XComGameState_Unit Soldier, out array<TTile> Supports,
    out array<float> Ranges)
{
    local XComGameState_Unit Member;
    local int PlayerID;
    local float Sight;
    local array<int> Identities;

    Supports.Length = 0;
    Ranges.Length = 0;
    PlayerID = Soldier.GetAssociatedPlayerID();
    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Member)
    {
        if (Member == Soldier || !class'APX_SquadPlanner'.static.IsLocalSoldier(Member, PlayerID)
            || Member.IsConcealed() || Member.UnitSize != 1)
            continue;
        if (Identities.Find(Member.ObjectID) != INDEX_NONE || Identities.Length >= 8)
            return false;
        Identities.AddItem(Member.ObjectID);
        Sight = SharedSight(Member, PartnerReaction(Member));
        if (Sight <= 0.0 || `XWORLD.IsTileOutOfRange(Member.TileLocation))
            continue;
        Supports.AddItem(Member.TileLocation);
        Ranges.AddItem(Sight);
    }
    return Supports.Length > 0;
}

/** Count all available reactions on one and the same sampled tile.
 * The caller reserves enough LOS checks for every member before comparing. */
private static function int SupportOnSample(const out array<TTile> Supports,
    const out array<float> Ranges, TTile Sample, out int RemainingLOS)
{
    local int Index, Count;

    Count = 0;
    for (Index = 0; Index < Supports.Length; ++Index)
    {
        --RemainingLOS;
        if (SharedRay(Supports[Index], Sample, Ranges[Index]))
            ++Count;
    }
    return Count;
}

/** The SDK goal is not necessarily the next tile. Sample the segment
 * toward each admissible direction, plus forward and lateral approaches.
 * Use the world step rather than coordinates taken from a particular map.
 */
private static function BuildApproachSamples(TTile EnemyTile, TTile Destination, float Advance,
    const out array<TTile> Choices, out array<TTile> Samples)
{
    local TTile Goal, Projected, Existing;
    local vector StartPoint, Direction, Side, EndPoint;
    local bool bDuplicate;

    Samples.Length = 0;
    StartPoint = `XWORLD.GetPositionFromTileCoordinates(EnemyTile);
    Direction = `XWORLD.GetPositionFromTileCoordinates(Destination) - StartPoint;
    Advance = FMin(Advance, VSize(Direction));
    if (Advance <= 0.0)
        return;
    Direction = Normal(Direction);
    Side.X = Direction.Y * 2.0 * class'XComWorldData'.const.WORLD_StepSize;
    Side.Y = -Direction.X * 2.0 * class'XComWorldData'.const.WORLD_StepSize;
    EndPoint = StartPoint + Direction * Advance;
    AddCandidatePoint(StartPoint + Direction * (Advance * 0.5), StartPoint, 1.0, Samples);
    AddCandidatePoint(EndPoint, StartPoint, 1.0, Samples);
    AddCandidatePoint(EndPoint + Side, StartPoint, 1.0, Samples);
    AddCandidatePoint(EndPoint - Side, StartPoint, 1.0, Samples);
    foreach Choices(Goal)
    {
        Projected = ProjectApproach(StartPoint, Goal, Advance);
        bDuplicate = Projected == EnemyTile || `XWORLD.IsTileOutOfRange(Projected);
        foreach Samples(Existing)
        {
            if (Existing == Projected)
                bDuplicate = true;
        }
        if (!bDuplicate)
            Samples.AddItem(Projected);
    }
}

/** Compare all friendly positions against identical samples. The enemy
 * might stay put. Reject partial coverage if the shared ray pool runs out.
 */
private static function int SharedSegment(TTile Origin, TTile Destination, const out array<TTile> Supports,
    const out array<float> Ranges, const out array<TTile> Samples, float Sight,
    out int RemainingLOS, out string Detail)
{
    local int SharedNow, SharedAfter, AloneNow, AloneAfter;
    local TTile Sample;
    local bool bNow, bAfter, bSupport;
    local int Participants, BestNow, BestAfter;

    if (Supports.Length == 0 || Supports.Length != Ranges.Length
        || RemainingLOS < Samples.Length * (2 + Supports.Length))
        return 0;
    BestNow = 0;
    BestAfter = 0;
    foreach Samples(Sample)
    {
        RemainingLOS -= 2;
        bNow = SharedRay(Origin, Sample, Sight);
        bAfter = SharedRay(Destination, Sample, Sight);
        Participants = SupportOnSample(Supports, Ranges, Sample, RemainingLOS);
        bSupport = Participants > 0;
        if (bNow && bSupport)
            BestNow = Max(BestNow, Participants + 1);
        if (bAfter && bSupport)
            BestAfter = Max(BestAfter, Participants + 1);
        if (bNow && bSupport)
            ++SharedNow;
        if (bAfter && bSupport)
            ++SharedAfter;
        if (bNow && !bSupport)
            ++AloneNow;
        if (bAfter && !bSupport)
            ++AloneAfter;
    }
    Detail = "shared_now=" $ SharedNow @ "shared_after=" $ SharedAfter
        @ "alone_now=" $ AloneNow @ "alone_after=" $ AloneAfter
        @ "shooters_now=" $ BestNow @ "shooters_after=" $ BestAfter;
    if (BestAfter < BestNow)
        return -1;
    if (BestAfter > BestNow && AloneAfter <= AloneNow)
        return 1;
    if (SharedAfter < SharedNow || (SharedAfter == 0 && AloneAfter > AloneNow))
        return -1;
    if (SharedAfter > SharedNow && AloneAfter <= AloneNow)
        return 1;
    return 0;
}

/** Only break a tie between two positions with no current target. Stand
 * against an isolated advance and avoid contradictory preferences across groups.
 */
static function int CompareSharedApproach(XComGameState_Unit Soldier,
    XComGameState_Ability Shot, TTile Destination, int HistoryIndex,
    const out array<StateObjectReference> KnownUnits, out int RemainingDetectors,
    out int RemainingLOS, out string Evidence)
{
    local XComGameState_Unit Enemy;
    local XComGameState_AIGroup Group;
    local StateObjectReference Ref;
    local int Choice, Preference;
    local float Sight, Mobility;
    local array<TTile> Choices, Samples, Supports;
    local array<float> Ranges;
    local string Detail, Model;

    if (Soldier == none || Shot == none || `XWORLD == none || `XCOMHISTORY == none
        || !class'APX_FullIntel'.default.EnableFullIntel || `XCOMHISTORY.GetCurrentHistoryIndex() != HistoryIndex
        || Soldier.IsConcealed() || Soldier.UnitSize != 1 || KnownUnits.Length > 8
        || RemainingDetectors < KnownUnits.Length || RemainingLOS < 12 * KnownUnits.Length)
        return 0;
    Sight = SharedSight(Soldier, Shot);
    if (Sight <= 0.0 || !LanePartners(Soldier, Supports, Ranges))
    {
        Evidence $= " shared_gate=unavailable_reaction";
        return 0;
    }
    Evidence $= " supporters=" $ Supports.Length;
    foreach KnownUnits(Ref)
    {
        --RemainingDetectors;
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
        if (Enemy == none || !Soldier.IsEnemyUnit(Enemy) || Enemy.IsCivilian()
            || !Enemy.IsAlive() || Enemy.IsIncapacitated() || Enemy.UnitSize != 1
            || class'APX_CombatPlanner'.static.IsReclaimableControlledSquadmate(Soldier, Enemy)
            || `XWORLD.IsTileOutOfRange(Enemy.TileLocation))
            continue;
        Group = VerifiedMeleeContactGroup(Enemy, HistoryIndex);
        Mobility = Enemy.GetCurrentStat(eStat_Mobility);
        if (Group == none || Mobility <= 0.0)
            continue;
        Model = PatrolCandidates(Group, HistoryIndex, Enemy.GetAssociatedPlayerID(), Choices);
        BuildApproachSamples(Enemy.TileLocation, Destination, `METERSTOUNITS(Mobility), Choices, Samples);
        if (RemainingLOS < Samples.Length * (2 + Supports.Length))
        {
            Evidence $= " shared_gate=ray_budget";
            return 0;
        }
        Choice = SharedSegment(Soldier.TileLocation, Destination, Supports, Ranges, Samples,
            Sight, RemainingLOS, Detail);
        Evidence $= " enemy=" $ Enemy.ObjectID @ "model=" $ Model @ "directions=" $ Choices.Length @ Detail;
        if (Preference * Choice < 0)
            return 0;
        if (Choice != 0)
            Preference = Choice;
    }
    if (`XCOMHISTORY.GetCurrentHistoryIndex() != HistoryIndex)
        return 0;
    return Preference;
}

/** A better position must retain an existing lane, expose fewer distinct
 * groups without replacing any with another group, and preserve protection.
 * A previously observed approaching group remains a useful lane to retain.
 */
private static function bool IsNarrowerRoutineReaction(const out array<int> Better,
    const out array<int> Other, int BetterUncovered, int OtherUncovered, int ApproachingGroupID)
{
    local int GroupID;

    if (Better.Length <= 0 || Better.Length >= Other.Length || BetterUncovered > OtherUncovered
        || (ApproachingGroupID > 0 && Other.Find(ApproachingGroupID) != INDEX_NONE
            && Better.Find(ApproachingGroupID) == INDEX_NONE))
        return false;
    foreach Better(GroupID)
    {
        if (Other.Find(GroupID) == INDEX_NONE)
            return false;
    }
    return true;
}

/** Compare the current tile and one already qualified endpoint. Return 1
 * for the endpoint, -1 for the current tile, or 0 to keep ordinary ranking.
 * Only current geometry and the installed reaction's local range are used.
 */
static function int CompareRoutineReactionPositions(XComGameState_Unit Soldier,
    XComGameState_Ability ReactionShot, TTile Destination, int HistoryIndex, int VerifiedPatrolGroupID,
    const out array<StateObjectReference> KnownUnits, out int RemainingDetectors, out int RemainingLOS,
    out string Evidence)
{
    local XComGameStateHistory History;
    local array<int> NowGroups;
    local array<int> MoveGroups;
    local int NowUncovered, MoveUncovered, ApproachingGroupID;
    local float MinRange, MaxRange, SightRange;

    Evidence = "geometry_unconfirmed";
    History = `XCOMHISTORY;
    if (Soldier == none || ReactionShot == none || History == none
        || History.GetCurrentHistoryIndex() != HistoryIndex || `XWORLD == none
        || `TACTICALRULES == none || `TACTICALRULES.VisibilityMgr == none
        || !class'APX_FullIntel'.default.EnableFullIntel
        || !HasRoutinePairBudget(2, KnownUnits.Length, RemainingDetectors)
        || KnownUnits.Length <= 0 || RemainingLOS <= 0 || Destination == Soldier.TileLocation
        || `XWORLD.IsTileOutOfRange(Soldier.TileLocation) || `XWORLD.IsTileOutOfRange(Destination))
        return 0;

    ReactionShot.GetValidWeaponRange(MinRange, MaxRange);
    SightRange = `METERSTOUNITS(Soldier.GetVisibilityRadius());
    if (MaxRange <= 0.0)
        MaxRange = SightRange;
    MaxRange = FMin(MaxRange, SightRange);
    if (MinRange < 0.0 || MaxRange <= MinRange)
        return 0;
    if (!ReadRoutineReactionGroups(Soldier, Soldier.TileLocation, KnownUnits, HistoryIndex,
        MinRange, MaxRange, RemainingDetectors, RemainingLOS, NowGroups, NowUncovered))
        return 0;
    if (!ReadRoutineReactionGroups(Soldier, Destination, KnownUnits, HistoryIndex,
        MinRange, MaxRange, RemainingDetectors, RemainingLOS, MoveGroups, MoveUncovered))
        return 0;
    if (History != `XCOMHISTORY || History.GetCurrentHistoryIndex() != HistoryIndex)
        return 0;

    if (WasMeleeGroupApproaching(Soldier, VerifiedPatrolGroupID, VerifiedPatrolGroupID, HistoryIndex))
        ApproachingGroupID = VerifiedPatrolGroupID;
    Evidence = "groups_now=" $ NowGroups.Length @ "groups_after=" $ MoveGroups.Length
        @ "uncovered_now=" $ NowUncovered @ "uncovered_after=" $ MoveUncovered
        @ "prior_approach_group=" $ ApproachingGroupID;
    if (NowGroups.Length == 0 && MoveGroups.Length == 0)
        return CompareSharedApproach(Soldier, ReactionShot, Destination, HistoryIndex, KnownUnits,
            RemainingDetectors, RemainingLOS, Evidence);
    if (NowGroups.Length > 0 && MoveGroups.Length == 0)
        return -1;
    if (NowGroups.Length == 0 && MoveGroups.Length == 1 && MoveUncovered == 0)
        return 1;
    if (IsNarrowerRoutineReaction(MoveGroups, NowGroups, MoveUncovered, NowUncovered, ApproachingGroupID))
        return 1;
    if (IsNarrowerRoutineReaction(NowGroups, MoveGroups, NowUncovered, MoveUncovered, ApproachingGroupID))
        return -1;
    return 0;
}
