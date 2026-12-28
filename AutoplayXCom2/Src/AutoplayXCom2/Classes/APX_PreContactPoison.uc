/** Bounded current-position preparation before an ordinary contact-opening move.
 * Uses current installed actions and one bounded native path for a short alternative.
 * A nominal shared-field possibility is not a predicted hit.
 */
class APX_PreContactPoison extends Object;

const LosesWeaponAction = 1;
const RetainsWeaponAction = 2;
const UnverifiedStationaryAction = 4;
const PreparationReactionLimit = 64;
const PreparationActionLimit = 64;
const PreparationListLimit = 512;
const PreparationGrantLimit = 16;
const PreparationCenterLimit = 512;

/** Local to one unit, equipped item and position. Share probes between arm
 * actions without retaining any game state across decisions or endpoints.
 */
struct PreparationScan
{
    var int Inputs, Ready, Eligible, Checked, Prefix, ReactionLanes;
    var bool bReaction, bLimit;
    var array<name> Grants;
    var array<int> SeenIDs;
    var array<int> CheckedReady;
    var array<int> CheckedNoTargets;
    var array<XComGameState_Ability> Linked;
};

/** Supported persistent poison cylinder, caster position and optional movement allowance. */
struct PoisonEnvelope
{
    var vector CasterMeters;
    var float ThrowMeters;
    var float RadiusMeters;
    var float ApproachMeters;
};

/** One living owned unit's current tile; includes downed potential victims. */
struct OwnPosition
{
    var int UnitID;
    var TTile Tile;
};

/** One distinct soldier projected onto a ground level for a single endpoint. */
struct PoisonPoint
{
    var int UnitID, Level;
    var vector Meters;
};

/** Upper and witnessed counts for a single field, never sums over sources. */
struct PoisonCoverage
{
    var int Confirmed, Possible;
};

/** One current-position read shared by both roles within a single search. */
struct ShortWeaponRead
{
    var int UnitID;
    var int Options;
    var int Lanes;
    var string Detail;
};

/** A stationary action at risk and a mover with a possible post-blue action. */
struct ShortPair
{
    var OwnPosition Shooter;
    var int MoverID;
};

/** Best sampled split so far. The native path and endpoint action are still unverified. */
struct ShortChoice
{
    var XComGameState_Unit Mover;
    var int ShooterID;
    var int Reduction;
    var float Gain;
    var TTile Destination;
    var TTile Goal;
};

/** Keep one observational alternative, not a path or a promise of legality.
 * Rank: 0 no evidence, 1 not evaluated, 2 contact budget Unknown,
 * 3 already-qualified planner Clear discarded, 4 returned Clear rejected
 * at the existing controller/comparison gate. Higher rank is more specific.
 * All outputs are scalar so callers do not depend on a foreign mod struct.
 * Ties retain scan order unless another qualified candidate has a higher
 * ordinary score. Does not evaluate a route or affect gameplay.
 */
static function NotePreparationTrace(out int TraceRank, out int TraceUnitID,
    out string TraceStage, out float TraceScore, int Rank, int UnitID,
    string Stage, optional float Score)
{
    if (Rank <= 0 || Rank > 4 || UnitID <= 0 || Stage == "")
        return;
    if (Rank < TraceRank || (Rank == TraceRank && (Rank < 3 || Score <= TraceScore)))
        return;
    TraceRank = Rank;
    TraceUnitID = UnitID;
    TraceStage = Stage;
    TraceScore = Score;
}

/** Record only an explicitly reported Unknown caused by existing work limits,
 * not a geometry failure or a guessed budget exhaustion.
 */
static function NotePreparationBudget(out int TraceRank, out int TraceUnitID,
    out string TraceStage, out float TraceScore, int UnitID,
    int ContactStatus, string ContactReason)
{
    if (ContactStatus < 0 && (ContactReason == "decision_budget"
        || ContactReason == "detector_pair_budget" || ContactReason == "tile_budget"
        || ContactReason == "detector_budget" || ContactReason == "los_budget"
        || ContactReason == "group_budget"))
        NotePreparationTrace(TraceRank, TraceUnitID, TraceStage, TraceScore,
            2, UnitID, ContactReason);
}

/** Render the one retained observation. Only a genuinely qualified planner
 * candidate has a meaningful ordinary score; a controller veto stays a veto.
 */
static function string DescribePreparationTrace(int TraceRank, int TraceUnitID,
    string TraceStage, float TraceScore)
{
    local string TraceState, Detail;
    if (TraceRank == 0)
        return "aoe_alt_state=no_qualified_evidence";
    if (TraceRank == 1)
        TraceState = "not_evaluated";
    else if (TraceRank == 2)
        TraceState = "budget_unknown";
    else
        TraceState = "checked_clear";
    Detail = "aoe_alt_state=" $ TraceState @ "aoe_alt_stage=" $ TraceStage
        @ "aoe_alt_unit=" $ TraceUnitID;
    if (TraceRank >= 3)
        Detail = Detail @ "aoe_alt_score=" $ TraceScore;
    return Detail;
}

/** Accept only actual contact caution, not a budget Unknown or a traversal warning. */
static function bool IsContactOpeningEvidence(string Evidence)
{
    return InStr(Evidence, "status=1 reason=revealed_native_geometry_los ") == 0
        || InStr(Evidence, "status=1 reason=moving_soldier_detection ") == 0;
}

/** A clear first-blue ticket already proves the existing full path checks.
 * No second inspection or new native path is requested by this consumer.
 */
static function bool IsClearPreparationEvidence(string Evidence, int FirstBlue, int EmergencyRoute)
{
    return FirstBlue > 0 && EmergencyRoute == 0
        && InStr(Evidence, "status=0 reason=clear_current_snapshot_only ") == 0;
}

/** One preparation per own turn, only before actual ordinary contact opening. */
static function bool MayPrepare(bool bAlreadyPrepared, bool bCombatThreats,
    bool bPatrolActive, bool bUrgent, bool bSnapshotComplete, string MovePlanner,
    string Evidence)
{
    return !bAlreadyPrepared && !bCombatThreats && !bPatrolActive
        && !bUrgent && bSnapshotComplete && MovePlanner == "mission"
        && IsContactOpeningEvidence(Evidence);
}

/** Interpret the flattened #145 facts, not the ability or unit template name.
 * Source item, exact world mechanism/cylinder, positive nominal range, radius,
 * height and lifetime, and a known ground-only cylinder are all required.
 * Unknown/absent or out-of-contract data must not supply a risk envelope.
 */
static function bool HasPersistentPoisonRow(const out array<float> Values,
    const out array<int> Status, int Start, int SourceID)
{
    if (SourceID <= 0 || Start < 0
        || Start + class'APX_UnitStats'.const.PoisonFactCount > Values.Length
        || Values.Length != Status.Length)
        return false;
    return Status[Start + class'APX_UnitStats'.const.PoisonSource] == 1
        && Status[Start + class'APX_UnitStats'.const.PoisonWorldEffect] == 1
        && Values[Start + class'APX_UnitStats'.const.PoisonWorldEffect] == 1.0
        && Status[Start + class'APX_UnitStats'.const.PoisonCylinder] == 1
        && Values[Start + class'APX_UnitStats'.const.PoisonCylinder] == 1.0
        && Status[Start + class'APX_UnitStats'.const.PoisonGroundOnly] == 1
        && Values[Start + class'APX_UnitStats'.const.PoisonGroundOnly] == 1.0
        && Status[Start + class'APX_UnitStats'.const.PoisonThrowMeters] == 1
        && Values[Start + class'APX_UnitStats'.const.PoisonThrowMeters] > 0.0
        && Values[Start + class'APX_UnitStats'.const.PoisonThrowMeters] <= 1000.0
        && Status[Start + class'APX_UnitStats'.const.PoisonRadiusMeters] == 1
        && Values[Start + class'APX_UnitStats'.const.PoisonRadiusMeters] > 0.0
        && Values[Start + class'APX_UnitStats'.const.PoisonRadiusMeters] <= 1000.0
        && Status[Start + class'APX_UnitStats'.const.PoisonHeightMeters] == 1
        && Values[Start + class'APX_UnitStats'.const.PoisonHeightMeters] > 0.0
        && Status[Start + class'APX_UnitStats'.const.PoisonFieldTurns] == 1
        && Values[Start + class'APX_UnitStats'.const.PoisonFieldTurns] > 0.0;
}

/** Certify a concrete same-plane cylinder center in meters against both
 * point footprints and the caster's nominal 3D throw range. The caller has
 * already checked positive radius/range and a common ground tile level.
 * This is geometric evidence only, not a native aim, visibility or hit test.
 */
private static function bool IsSharedPoisonCenter(vector Candidate, vector FirstMeters,
    vector SecondMeters, vector CasterMeters, float RadiusMeters, float ThrowMeters)
{
    return Candidate.Z == FirstMeters.Z && Candidate.Z == SecondMeters.Z
        && VSizeSq(Candidate - FirstMeters) <= Square(RadiusMeters)
        && VSizeSq(Candidate - SecondMeters) <= Square(RadiusMeters)
        && VSizeSq(Candidate - CasterMeters) <= Square(ThrowMeters);
}

/** Fast midpoint witness for equal-radius same-level poison footprints.
 * Failing this single sample does not rule out a shared cylinder center.
 */
static function bool CanSharePoisonMidpoint(vector FirstMeters, vector SecondMeters,
    vector CasterMeters, bool bSameLevel, float RadiusMeters, float ThrowMeters)
{
    return bSameLevel && RadiusMeters > 0.0 && ThrowMeters > 0.0
        && IsSharedPoisonCenter((FirstMeters + SecondMeters) * 0.5,
            FirstMeters, SecondMeters, CasterMeters, RadiusMeters, ThrowMeters);
}

/** Project an already coplanar caster position onto one closed victim disk.
 * All coordinates and the positive radius are meters. Avoid division at
 * coincident positions; the projected point is then already inside the disk.
 */
private static function vector ClosestPoisonDiskPoint(vector VictimMeters,
    vector PlaneCaster, float RadiusMeters)
{
    local vector Offset;
    local float DistanceSquared;

    Offset = PlaneCaster - VictimMeters;
    DistanceSquared = VSizeSq(Offset);
    if (DistanceSquared <= Square(RadiusMeters))
        return PlaneCaster;
    return VictimMeters + Offset * (RadiusMeters / Sqrt(DistanceSquared));
}

/** Move a boundary candidate toward the midpoint using available throw slack.
 * Inputs share a local metric frame; midpoint lies in both victim disks.
 * Convexity of squared distance bounds a safe interpolation fraction by
 * (throw^2 - candidate distance^2) / (midpoint distance^2 - candidate distance^2).
 * Spend at most half that slack and at most half the segment. At zero slack
 * keep the exact candidate (including tangencies). The returned point is only
 * a witness proposal; the caller must still check all three original bounds.
 */
private static function vector InteriorPoisonWitness(vector Candidate, vector Midpoint,
    vector LocalCaster, float ThrowSquared, float MidpointSquared)
{
    local float CandidateSquared, Fraction;

    CandidateSquared = VSizeSq(Candidate - LocalCaster);
    if (CandidateSquared >= ThrowSquared)
        return Candidate;
    Fraction = 0.5;
    if (MidpointSquared > ThrowSquared)
        Fraction = FMin(Fraction, 0.5 * (ThrowSquared - CandidateSquared)
            / (MidpointSquared - CandidateSquared));
    return Candidate + (Midpoint - Candidate) * Fraction;
}

/** Look for one shared center of two equal-radius ground disks in throw range.
 * Work relative to the first footprint instead of rounding absolute centers.
 * The nearest point of the convex intersection is the projected caster,
 * a nearest point of either disk, or one of the two circle intersections.
 * Use available throw slack to move boundary candidates into the lens, then
 * certify actual squared bounds; never inflate either radius or throw range.
 * At most six center checks, no tile/LOS/ability query, RNG or readiness read.
 * Keep the common-level/point-footprint contract; native rasterization and
 * obstructions remain unverified. Roundoff at a zero-slack tangent can still
 * conservatively reject a witness; this is not a native aim guarantee.
 */
static function bool CanSharePoisonFieldGeometry(vector FirstMeters, vector SecondMeters,
    vector CasterMeters, bool bSameLevel, float RadiusMeters, float ThrowMeters)
{
    local vector Origin, Separation, Midpoint, LocalCaster, PlaneCaster, Candidate, ChordOffset;
    local float DistanceSquared, HalfChord, ThrowSquared, MidpointSquared;

    if (!bSameLevel || FirstMeters.Z != SecondMeters.Z || RadiusMeters <= 0.0 || ThrowMeters <= 0.0)
        return false;
    Origin = FirstMeters - FirstMeters;
    Separation = SecondMeters - FirstMeters;
    LocalCaster = CasterMeters - FirstMeters;
    DistanceSquared = VSizeSq(Separation);
    ThrowSquared = Square(ThrowMeters);
    if (DistanceSquared > Square(2.0 * RadiusMeters)
        || Square(LocalCaster.Z) > ThrowSquared)
        return false;
    Midpoint = Separation * 0.5;
    if (IsSharedPoisonCenter(Midpoint, Origin, Separation, LocalCaster, RadiusMeters, ThrowMeters))
        return true;
    MidpointSquared = VSizeSq(Midpoint - LocalCaster);
    PlaneCaster = LocalCaster + vect(0,0,1) * (0.0 - LocalCaster.Z);
    if (IsSharedPoisonCenter(PlaneCaster, Origin, Separation, LocalCaster, RadiusMeters, ThrowMeters))
        return true;
    Candidate = ClosestPoisonDiskPoint(Origin, PlaneCaster, RadiusMeters);
    Candidate = InteriorPoisonWitness(Candidate, Midpoint, LocalCaster, ThrowSquared, MidpointSquared);
    if (IsSharedPoisonCenter(Candidate, Origin, Separation, LocalCaster, RadiusMeters, ThrowMeters))
        return true;
    Candidate = ClosestPoisonDiskPoint(Separation, PlaneCaster, RadiusMeters);
    Candidate = InteriorPoisonWitness(Candidate, Midpoint, LocalCaster, ThrowSquared, MidpointSquared);
    if (IsSharedPoisonCenter(Candidate, Origin, Separation, LocalCaster, RadiusMeters, ThrowMeters))
        return true;
    // Coincident footprints were covered by the disk projection; no chord.
    if (DistanceSquared <= 0.0)
        return false;
    HalfChord = Sqrt(FMax(0.0, Square(RadiusMeters) - 0.25 * DistanceSquared));
    ChordOffset = (Separation cross vect(0,0,1)) * (HalfChord / Sqrt(DistanceSquared));
    Candidate = InteriorPoisonWitness(Midpoint + ChordOffset, Midpoint,
        LocalCaster, ThrowSquared, MidpointSquared);
    if (IsSharedPoisonCenter(Candidate, Origin, Separation, LocalCaster, RadiusMeters, ThrowMeters))
        return true;
    Candidate = InteriorPoisonWitness(Midpoint - ChordOffset, Midpoint,
        LocalCaster, ThrowSquared, MidpointSquared);
    return IsSharedPoisonCenter(Candidate, Origin, Separation, LocalCaster, RadiusMeters, ThrowMeters);
}

/** Value a reduction both now and relative to the projected ordinary opener.
 * With an independent preparation, compare both routes together against the
 * opener alone. Otherwise compare the single preparation against both baselines.
 */
static function float ScorePreparation(int CurrentPairs, int OpeningPairs,
    int PreparedPairs, float OrdinaryScore, float OpeningScore, optional int PreparedOpeningPairs = -1)
{
    local int Reduction;
    local float Value;

    if (PreparedOpeningPairs < 0)
        PreparedOpeningPairs = PreparedPairs;
    Reduction = Min(CurrentPairs - PreparedPairs, OpeningPairs - PreparedOpeningPairs);
    if (PreparedPairs < 0 || Reduction <= 0 || OrdinaryScore <= 2.0)
        return -10000.0;
    Value = OrdinaryScore + FMin(22.0, float(Reduction) * 13.0);
    if (Value <= OpeningScore)
        return -10000.0;
    return Value;
}

/** Estimate one standard move from the visible mobility stat and installed cost.
 * Require a declared standard cast that fits after one move on an ordinary turn.
 * The expanded radius is an upper bound on move-plus-throw distance. It supplies
 * no enemy readiness, path, LOS or prediction of an enemy action.
 */
private static function float ReadPoisonApproachMeters(XComGameState_Unit Enemy, int AbilityID, int HistoryIndex)
{
    local XComGameState_Ability Ability;
    local X2AbilityTemplate Template;
    local X2AbilityCost Cost;
    local X2AbilityCost_ActionPoints APCost;

    Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(
        AbilityID, eReturnType_Reference, HistoryIndex));
    if (Ability == none || Ability.bRemoved || Ability.OwnerStateObject.ObjectID != Enemy.ObjectID)
        return 0.0;
    Template = Ability.GetMyTemplate();
    if (!HasPreparationPointCost(Template))
        return 0.0;
    foreach Template.AbilityCosts(Cost)
    {
        APCost = X2AbilityCost_ActionPoints(Cost);
        if (APCost == none)
            continue;
        if (APCost.bAddWeaponTypicalCost || APCost.iNumPoints <= 0
            || APCost.iNumPoints >= class'X2CharacterTemplateManager'.default.StandardActionsPerTurn
            || APCost.AllowedTypes.Find(class'X2CharacterTemplateManager'.default.StandardActionPoint) == INDEX_NONE)
            return 0.0;
        return FMax(0.0, Enemy.GetCurrentStat(eStat_Mobility));
    }
    return 0.0;
}

/** Read-only, bounded use of the already acquired contact snapshot.
 * Limit 16 enemies, 32 confirmed envelopes, and each reader's existing
 * 128 installed rows. Count missing reads and unresolved effect rows so a
 * tie cannot be broken on partial coverage. Keep the existing pair scope.
 */
private static function bool CollectPoisonEnvelopes(XComGameState_Unit Observer,
    int HistoryIndex, const out array<StateObjectReference> Enemies,
    out array<PoisonEnvelope> Envelopes, optional bool bReadApproach, optional out int IncompleteSources)
{
    local StateObjectReference Ref;
    local XComGameState_Unit Enemy;
    local array<int> AbilityIDs, SourceIDs, Status;
    local array<float> Values;
    local int Index, Start;
    local PoisonEnvelope Envelope;

    Envelopes.Length = 0;
    IncompleteSources = 0;
    if (Observer == none || `XCOMHISTORY == none || `XWORLD == none
        || Enemies.Length < 1 || Enemies.Length > 16)
        return false;
    foreach Enemies(Ref)
    {
        if (`XCOMHISTORY.GetCurrentHistoryIndex() != HistoryIndex)
            return false;
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
        if (Enemy == none || Enemy.ObjectID != Ref.ObjectID)
        {
            ++IncompleteSources;
            continue;
        }
        if (!Enemy.IsAlive() || Enemy.IsIncapacitated() || Enemy.bRemovedFromPlay
            || !Observer.IsEnemyUnit(Enemy)
            || class'APX_CombatPlanner'.static.IsReclaimableControlledSquadmate(Observer, Enemy))
            continue;
        if (Enemy.UnitSize != 1 || `XWORLD.IsTileOutOfRange(Enemy.TileLocation))
        {
            ++IncompleteSources;
            continue;
        }
        if (!class'APX_UnitStats'.static.ReadUnitPoisonFields(`XCOMHISTORY,
            HistoryIndex, Observer.ObjectID, Enemy.ObjectID, AbilityIDs, SourceIDs, Values, Status)
            || SourceIDs.Length != AbilityIDs.Length
            || Values.Length != AbilityIDs.Length * class'APX_UnitStats'.const.PoisonFactCount
            || Values.Length != Status.Length)
        {
            ++IncompleteSources;
            continue;
        }
        for (Index = 0; Index < AbilityIDs.Length; ++Index)
        {
            Start = Index * class'APX_UnitStats'.const.PoisonFactCount;
            if (!HasPersistentPoisonRow(Values, Status, Start, SourceIDs[Index]))
            {
                if (Status[Start + class'APX_UnitStats'.const.PoisonWorldEffect]
                    != class'APX_UnitStats'.const.EquipmentAbsent)
                    ++IncompleteSources;
                continue;
            }
            if (Envelopes.Length >= 32)
                return false;
            Envelope.CasterMeters = `XWORLD.GetPositionFromTileCoordinates(Enemy.TileLocation)
                * class'XComWorldData'.const.WORLD_UNITS_TO_METERS_MULTIPLIER;
            Envelope.ThrowMeters = Values[Start + class'APX_UnitStats'.const.PoisonThrowMeters];
            Envelope.RadiusMeters = Values[Start + class'APX_UnitStats'.const.PoisonRadiusMeters];
            if (bReadApproach)
                Envelope.ApproachMeters = ReadPoisonApproachMeters(Enemy, AbilityIDs[Index], HistoryIndex);
            Envelopes.AddItem(Envelope);
        }
    }
    return Envelopes.Length > 0 && `XCOMHISTORY.GetCurrentHistoryIndex() == HistoryIndex;
}

/** Snapshot up to twelve living owned friendly point footprints.
 * Reject unsupported large units or overflow rather than undercount pairs.
 */
private static function bool CollectOwnPositions(XComGameState_Unit Observer,
    out array<OwnPosition> Positions)
{
    local XComGameState_Unit FriendUnit;
    local OwnPosition Entry;

    Positions.Length = 0;
    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', FriendUnit)
    {
        if (FriendUnit.GetAssociatedPlayerID() != Observer.GetAssociatedPlayerID()
            || FriendUnit.GetTeam() != eTeam_XCom || !FriendUnit.IsAlive()
            || FriendUnit.bRemovedFromPlay || FriendUnit.IsCivilian()
            || FriendUnit.GetMyTemplate() == none || FriendUnit.GetMyTemplate().bIsCosmetic
            || (FriendUnit.ObjectID != Observer.ObjectID && !Observer.IsFriendlyUnit(FriendUnit)))
            continue;
        if (Positions.Length >= 12 || FriendUnit.UnitSize != 1
            || `XWORLD.IsTileOutOfRange(FriendUnit.TileLocation))
            return false;
        Entry.UnitID = FriendUnit.ObjectID;
        Entry.Tile = FriendUnit.TileLocation;
        Positions.AddItem(Entry);
    }
    return Positions.Length >= 2;
}

/** Check both tiles against each known installed envelope, using the same
 * bounded shared-center predicate for present, opening and prepared counts.
 */
private static function bool SharesPoisonField(TTile FirstTile, TTile SecondTile,
    const out array<PoisonEnvelope> Envelopes, optional bool bApproachPairs)
{
    local vector FirstMeters, SecondMeters;
    local PoisonEnvelope Envelope;
    local float Reach;

    if (FirstTile.Z != SecondTile.Z)
        return false;
    FirstMeters = `XWORLD.GetPositionFromTileCoordinates(FirstTile)
        * class'XComWorldData'.const.WORLD_UNITS_TO_METERS_MULTIPLIER;
    SecondMeters = `XWORLD.GetPositionFromTileCoordinates(SecondTile)
        * class'XComWorldData'.const.WORLD_UNITS_TO_METERS_MULTIPLIER;
    foreach Envelopes(Envelope)
    {
        Reach = Envelope.ThrowMeters;
        if (bApproachPairs)
            Reach += Envelope.ApproachMeters;
        if (CanSharePoisonFieldGeometry(FirstMeters, SecondMeters, Envelope.CasterMeters,
            true, Envelope.RadiusMeters, Reach))
            return true;
    }
    return false;
}

/** Count each own pair at most once, even with multiple poison abilities.
 * The only hypothetical change is a candidate's own endpoint. No live state
 * is mutated. At most 66 pairs * 32 envelopes per comparison.
 */
private static function int CountPotentialPairs(const out array<OwnPosition> Positions,
    const out array<PoisonEnvelope> Envelopes, int MovingID, TTile Destination, optional bool bApproachPairs)
{
    local int FirstIndex, SecondIndex, Count;
    local TTile FirstTile, SecondTile;

    for (FirstIndex = 0; FirstIndex < Positions.Length; ++FirstIndex)
    {
        FirstTile = Positions[FirstIndex].Tile;
        if (Positions[FirstIndex].UnitID == MovingID)
            FirstTile = Destination;
        for (SecondIndex = FirstIndex + 1; SecondIndex < Positions.Length; ++SecondIndex)
        {
            SecondTile = Positions[SecondIndex].Tile;
            if (Positions[SecondIndex].UnitID == MovingID)
                SecondTile = Destination;
            if (SharesPoisonField(FirstTile, SecondTile, Envelopes, bApproachPairs))
                ++Count;
        }
    }
    return Count;
}

/** Count a single ground center relative to Anchor in meters. Only exact
 * squared distances contribute to Confirmed. The millimeter guard can only
 * raise Possible and request a retry, never grant reach or an extra victim.
 */
private static function bool MeasurePoisonCenter(vector Center, PoisonPoint Anchor,
    const out array<PoisonPoint> Points, PoisonEnvelope Envelope, out PoisonCoverage Best)
{
    local PoisonPoint Point;
    local float DistanceSquared, ThrowSquared;
    local int Confirmed, Possible;

    ThrowSquared = VSizeSq(Center - (Envelope.CasterMeters - Anchor.Meters));
    if (ThrowSquared > Square(Envelope.ThrowMeters + 0.001))
        return false;
    Confirmed = 0;
    Possible = 0;
    foreach Points(Point)
    {
        if (Point.Level != Anchor.Level || Point.Meters.Z != Anchor.Meters.Z)
            continue;
        DistanceSquared = VSizeSq(Center - (Point.Meters - Anchor.Meters));
        if (DistanceSquared <= Square(Envelope.RadiusMeters + 0.001))
            ++Possible;
        if (DistanceSquared <= Square(Envelope.RadiusMeters))
            ++Confirmed;
    }
    if (ThrowSquared <= Square(Envelope.ThrowMeters))
        Best.Confirmed = Max(Best.Confirmed, Confirmed);
    Best.Possible = Max(Best.Possible, Possible);
    return Possible > Best.Confirmed;
}

/** A rounded circle intersection can fall just outside a disk. Try a point
 * slightly toward the chord midpoint (disk center for a single projection).
 * All original bounds are checked again, including reach and other victims.
 */
private static function ProbePoisonCenter(vector Center, vector Interior, PoisonPoint Anchor,
    const out array<PoisonPoint> Points, PoisonEnvelope Envelope, out PoisonCoverage Best)
{
    if (MeasurePoisonCenter(Center, Anchor, Points, Envelope, Best))
        MeasurePoisonCenter(Center + (Interior - Center) * 0.0001, Anchor, Points, Envelope, Best);
}

/** For any covered subset, its intersection of disks has a point nearest
 * the projected caster. That point is the caster projection, the nearest
 * point of one disk or an intersection of two disk boundaries. Test all of
 * these on each level, keeping one caster and one effect per candidate.
 * Up to N squared candidates, plus at most one roundoff retry per candidate.
 */
private static function MeasurePoisonEnvelope(const out array<PoisonPoint> Points,
    PoisonEnvelope Envelope, out PoisonCoverage Best)
{
    local int FirstIndex, SecondIndex;
    local PoisonPoint Anchor, Other;
    local vector LocalCaster, PlaneCaster, Separation, Midpoint, ChordOffset, Origin;
    local float DistanceSquared, HalfChord;

    Origin = vect(0,0,0);
    for (FirstIndex = 0; FirstIndex < Points.Length; ++FirstIndex)
    {
        Anchor = Points[FirstIndex];
        LocalCaster = Envelope.CasterMeters - Anchor.Meters;
        PlaneCaster = LocalCaster + vect(0,0,1) * (0.0 - LocalCaster.Z);
        ProbePoisonCenter(ClosestPoisonDiskPoint(Origin, PlaneCaster, Envelope.RadiusMeters),
            Origin, Anchor, Points, Envelope, Best);
        for (SecondIndex = FirstIndex + 1; SecondIndex < Points.Length; ++SecondIndex)
        {
            Other = Points[SecondIndex];
            if (Anchor.Level != Other.Level || Anchor.Meters.Z != Other.Meters.Z)
                continue;
            Separation = Other.Meters - Anchor.Meters;
            DistanceSquared = VSizeSq(Separation);
            if (DistanceSquared <= 0.0 || DistanceSquared > Square(2.0 * Envelope.RadiusMeters))
                continue;
            Midpoint = Separation * 0.5;
            HalfChord = Sqrt(FMax(0.0, Square(Envelope.RadiusMeters) - 0.25 * DistanceSquared));
            ChordOffset = (Separation cross vect(0,0,1)) * (HalfChord / Sqrt(DistanceSquared));
            ProbePoisonCenter(Midpoint + ChordOffset, Midpoint, Anchor, Points, Envelope, Best);
            ProbePoisonCenter(Midpoint - ChordOffset, Midpoint, Anchor, Points, Envelope, Best);
        }
    }
}

/** Maximum simultaneous exposure for one already vetted endpoint. Copy the
 * metric positions once, never change the roster. Reject an incomplete scan
 * before probing any centers and keep unresolved boundary cases unknown.
 */
private static function int PeakPoisonExposure(const out array<OwnPosition> Positions,
    const out array<PoisonEnvelope> Envelopes, int MovingID, TTile Destination)
{
    local array<PoisonPoint> Points;
    local OwnPosition Entry;
    local PoisonPoint Point;
    local PoisonEnvelope Envelope;
    local PoisonCoverage Best;
    local TTile Tile;

    if (Positions.Length < 3 || Positions.Length > 12 || Envelopes.Length < 1 || Envelopes.Length > 32
        || Positions.Length * Positions.Length * Envelopes.Length > PreparationCenterLimit
        || MovingID <= 0 || Positions.Find('UnitID', MovingID) == INDEX_NONE
        || `XWORLD == none || `XWORLD.IsTileOutOfRange(Destination))
        return INDEX_NONE;
    foreach Positions(Entry)
    {
        if (Entry.UnitID <= 0 || Points.Find('UnitID', Entry.UnitID) != INDEX_NONE)
            return INDEX_NONE;
        Tile = Entry.Tile;
        if (Entry.UnitID == MovingID)
            Tile = Destination;
        Point.UnitID = Entry.UnitID;
        Point.Level = Tile.Z;
        Point.Meters = `XWORLD.GetPositionFromTileCoordinates(Tile)
            * class'XComWorldData'.const.WORLD_UNITS_TO_METERS_MULTIPLIER;
        Points.AddItem(Point);
    }
    Best.Confirmed = 0;
    Best.Possible = 0;
    foreach Envelopes(Envelope)
    {
        if (Envelope.RadiusMeters <= 0.0 || Envelope.ThrowMeters <= 0.0)
            return INDEX_NONE;
        MeasurePoisonEnvelope(Points, Envelope, Best);
    }
    if (Best.Possible > Best.Confirmed)
        return INDEX_NONE;
    return Best.Confirmed;
}

/** Confirm native ordinary-move eligibility and the standard points needed for a blue. */
private static function bool CanPrepareWithBlue(XComGameState_Unit Opener, XComGameState_Unit Preparer)
{
    return Preparer != none && Preparer.IsAlive() && !Preparer.bRemovedFromPlay
        && Preparer.IsAbleToAct() && Preparer.GetAssociatedPlayerID() == Opener.GetAssociatedPlayerID()
        && (Preparer.ObjectID == Opener.ObjectID || Opener.IsFriendlyUnit(Preparer))
        && Preparer.NumActionPoints() >= 2 && Preparer.NumActionPoints('standard') >= 2
        && Preparer.NumActionPointsForMoving() >= 2
        && class'APX_MissionPlanner'.static.HasLegalMove(Preparer)
        && !class'APX_HazardKnowledge'.static.NeedsPoisonEscape(Preparer);
}

/** Confirm a proposed full native path fits the ordinary blue movement allowance. */
private static function bool IsPreparationBlue(XComGameState_Unit Opener,
    XComGameState_Unit Preparer, const out array<TTile> Path)
{
    local XGUnit Visualizer;
    local float Cost;

    if (!CanPrepareWithBlue(Opener, Preparer)
        || Path.Length < 2 || Path.Length > 64 || Path[0] != Preparer.TileLocation)
        return false;
    Visualizer = XGUnit(Preparer.GetVisualizer());
    if (Visualizer == none || Visualizer.m_kReachableTilesCache == none)
        return false;
    Cost = Visualizer.m_kReachableTilesCache.GetPathCostToTile(Path[Path.Length - 1]);
    return Cost >= 0.0 && Cost <= Visualizer.GetMobility();
}

/** Match one plain damaging shot from a weapon, including renamed templates. */
private static function bool IsPreparationShot(X2AbilityTemplate Template,
    X2WeaponTemplate Weapon, bool bReaction)
{
    local X2AbilityToHitCalc_StandardAim Aim;

    if (Template == none || Template.AbilityTargetStyle == none
        || Template.AbilityTargetStyle.Class != class'X2AbilityTarget_Single'
        || Template.AbilityMultiTargetStyle != none || Template.AbilityToHitCalc == none
        || Template.AbilityToHitCalc.Class != class'X2AbilityToHitCalc_StandardAim'
        || (Template.TargetingMethod != none && Template.TargetingMethod.default.ProvidesPath))
        return false;
    Aim = X2AbilityToHitCalc_StandardAim(Template.AbilityToHitCalc);
    return !Aim.bMeleeAttack && !Aim.bIndirectFire && !Aim.bMultiTargetOnly
        && Aim.bReactionFire == bReaction
        && (class'APX_FlankForecast'.static.ReadEffectFlags(Template.AbilityTargetEffects, Weapon)
            & class'APX_FlankForecast'.const.Damage) != 0;
}

/** Read the point reserved by an actual arm action before inspecting any unit references. */
private static function name PreparationReservePoint(X2AbilityTemplate ArmTemplate, X2WeaponTemplate Weapon)
{
    local X2Effect Effect;
    local X2Effect_ReserveOverwatchPoints Reserve;
    local name ReservePoint;

    if (ArmTemplate == none || ArmTemplate.AbilityTargetStyle == none
        || ArmTemplate.AbilityTargetStyle.Class != class'X2AbilityTarget_Self'
        || ArmTemplate.AbilityMultiTargetStyle != none || ArmTemplate.AbilityTargetEffects.Length > 16)
        return '';
    foreach ArmTemplate.AbilityTargetEffects(Effect)
    {
        Reserve = X2Effect_ReserveOverwatchPoints(Effect);
        if (Reserve == none || Reserve.Class != class'X2Effect_ReserveOverwatchPoints' || Reserve.NumPoints <= 0)
            continue;
        ReservePoint = Reserve.ReserveType;
        if (ReservePoint == class'X2Effect_ReserveOverwatchPoints'.default.ReserveType && Weapon.OverwatchActionPoint != '')
            ReservePoint = Weapon.OverwatchActionPoint;
        return ReservePoint;
    }
    return '';
}

/** Match the installed reaction's point cost and the movement event that can trigger it. */
private static function bool MatchesPreparationReaction(X2AbilityTemplate Template,
    X2WeaponTemplate Weapon, name ReservePoint)
{
    local X2AbilityTrigger Trigger;
    local X2AbilityTrigger_EventListener Listener;
    local X2AbilityCost Cost;
    local X2AbilityCost_ReserveActionPoints ReservedCost;
    local bool bSpendsReservedPoint;

    if (!IsPreparationShot(Template, Weapon, true)
        || Template.AbilityCosts.Length > 8 || Template.AbilityTriggers.Length > 16)
        return false;
    bSpendsReservedPoint = false;
    foreach Template.AbilityCosts(Cost)
    {
        ReservedCost = X2AbilityCost_ReserveActionPoints(Cost);
        if (ReservedCost != none && ReservedCost.iNumPoints == 1
            && ReservedCost.AllowedTypes.Find(ReservePoint) != INDEX_NONE)
            bSpendsReservedPoint = true;
    }
    if (!bSpendsReservedPoint)
        return false;
    foreach Template.AbilityTriggers(Trigger)
    {
        Listener = X2AbilityTrigger_EventListener(Trigger);
        if (Listener != none && Listener.ListenerData.EventID == 'ObjectMoved')
            return true;
    }
    return false;
}

/** Resolve an installed reference once. Template names are lookup keys only.
 * Always verify the actual state, owner, source item and reaction mechanics.
 */
private static function XComGameState_Ability ReadReactionRef(XComGameState_Unit Soldier,
    int AbilityID, int WeaponID, X2WeaponTemplate Weapon, name ReservePoint,
    out PreparationScan Scan, optional name Grant)
{
    local XComGameState_Ability Shot;

    if (AbilityID <= 0 || Scan.SeenIDs.Find(AbilityID) != INDEX_NONE)
        return none;
    Scan.SeenIDs.AddItem(AbilityID);
    Shot = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(AbilityID));
    if (Shot == none || Shot.bRemoved || Shot.ObjectID != AbilityID
        || Shot.OwnerStateObject.ObjectID != Soldier.ObjectID || Shot.SourceWeapon.ObjectID != WeaponID
        || (Grant != '' && Shot.GetMyTemplateName() != Grant))
        return none;
    Scan.Linked.AddItem(Shot);
    if (MatchesPreparationReaction(Shot.GetMyTemplate(), Weapon, ReservePoint))
        return Shot;
    return none;
}

/** Query the installed grants of the arm action and equipped item. The native
 * lookup can also visit subsystems, so require a direct soldier reference.
 * Bound both the inspected grant slots and distinct native calls per read.
 */
private static function XComGameState_Ability FindGrantedReaction(XComGameState_Unit Soldier,
    name ReservePoint, int WeaponID, X2WeaponTemplate Weapon, const out array<name> Grants,
    out PreparationScan Scan)
{
    local StateObjectReference WeaponRef, Ref;
    local XComGameState_Ability Shot;
    local name Grant;
    local int Checked;

    WeaponRef.ObjectID = WeaponID;
    Checked = 0;
    foreach Grants(Grant)
    {
        if (Checked >= PreparationGrantLimit || Scan.Grants.Length >= PreparationGrantLimit)
        {
            Scan.bLimit = true;
            return none;
        }
        ++Checked;
        if (Grant == '' || Scan.Grants.Find(Grant) != INDEX_NONE)
            continue;
        Scan.Grants.AddItem(Grant);
        Ref = Soldier.FindAbility(Grant, WeaponRef);
        if (Ref.ObjectID <= 0 || Soldier.Abilities.Find('ObjectID', Ref.ObjectID) == INDEX_NONE)
            continue;
        Shot = ReadReactionRef(Soldier, Ref.ObjectID, WeaponID, Weapon, ReservePoint, Scan, Grant);
        if (Shot != none)
            return Shot;
    }
    return none;
}

/** Long lists use weapon-qualified grants first. The ordinary bounded scan
 * remains available for grants installed by other means, including mods.
 * Each reserve must independently match a movement trigger and a point cost.
 */
private static function XComGameState_Ability FindPreparationReaction(XComGameState_Unit Soldier,
    name ReservePoint, int WeaponID, X2WeaponTemplate Weapon, X2AbilityTemplate ArmTemplate,
    out PreparationScan Scan)
{
    local XComGameState_Ability Shot;
    local int AbilityID;

    if (ReservePoint == '' || WeaponID <= 0 || Weapon == none || ArmTemplate == none)
        return none;
    Scan.bReaction = true;
    foreach Scan.Linked(Shot)
    {
        if (MatchesPreparationReaction(Shot.GetMyTemplate(), Weapon, ReservePoint))
            return Shot;
    }
    if (Soldier.Abilities.Length > PreparationReactionLimit && Soldier.Abilities.Length <= PreparationListLimit)
    {
        Shot = FindGrantedReaction(Soldier, ReservePoint, WeaponID, Weapon, ArmTemplate.AdditionalAbilities, Scan);
        if (Shot != none)
            return Shot;
        Shot = FindGrantedReaction(Soldier, ReservePoint, WeaponID, Weapon, Weapon.Abilities, Scan);
        if (Shot != none)
            return Shot;
    }
    while (Scan.Prefix < Soldier.Abilities.Length && Scan.Prefix < PreparationReactionLimit)
    {
        AbilityID = Soldier.Abilities[Scan.Prefix].ObjectID;
        Scan.Prefix += 1;
        Shot = ReadReactionRef(Soldier, AbilityID, WeaponID, Weapon, ReservePoint, Scan);
        if (Shot != none)
            return Shot;
    }
    if (Scan.Prefix < Soldier.Abilities.Length)
        Scan.bLimit = true;
    return none;
}

/** Prove one current-position line in the known snapshot using leftover LOS checks.
 * A clear default line and sight/range only certify a nominal opportunity.
 */
private static function bool HasPreparationWeaponLane(XComGameState_Unit Soldier, TTile Position,
    XComGameState_Ability Shot, X2WeaponTemplate Weapon, const out array<StateObjectReference> Enemies,
    out int RemainingLOS)
{
    local StateObjectReference Ref;
    local XComGameState_Unit Enemy;
    local X2AbilityTarget_Single TargetStyle;
    local GameRulesCache_VisibilityInfo Visibility;
    local float SightRange, WeaponRange;

    if (!class'APX_FullIntel'.static.CanPlanAtTile(Soldier, Position))
        return false;
    SightRange = `METERSTOUNITS(Soldier.GetVisibilityRadius());
    if (SightRange <= 0.0)
        return false;
    if (Weapon.iRange > 0)
    {
        TargetStyle = X2AbilityTarget_Single(Shot.GetMyTemplate().AbilityTargetStyle);
        if (!TargetStyle.OnlyIncludeTargetsInsideWeaponRange)
            return false;
        WeaponRange = TargetStyle.GetHitRange(Shot);
        if (WeaponRange <= 0.0)
            return false;
        SightRange = FMin(SightRange, WeaponRange);
    }
    foreach Enemies(Ref)
    {
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
        if (Enemy == none || Enemy.GetMyTemplate() == none || Enemy.IsMindControlled()
            || !class'APX_CombatPlanner'.static.IsVisibleHostile(Soldier, Enemy, Enemies)
            || !class'APX_FullIntel'.static.CanPlanAtTile(Soldier, Enemy.TileLocation))
            continue;
        if (RemainingLOS <= 0)
            return false;
        --RemainingLOS;
        Visibility.DefaultTargetDist = -1.0;
        if (`XWORLD.CanSeeTileToTile(Position, Enemy.TileLocation, Visibility)
            && Visibility.bVisibleFromDefault && Visibility.DefaultTargetDist >= 0.0
            && Visibility.DefaultTargetDist <= Square(SightRange))
            return true;
    }
    return false;
}

/** Use the native available action and one ordinary AP cost for the post-blue comparison. */
private static function bool HasPreparationPointCost(X2AbilityTemplate Template)
{
    local X2AbilityCost Cost;
    local bool bHasCost;

    if (Template == none || Template.AbilityCosts.Length > 8)
        return false;
    bHasCost = false;
    foreach Template.AbilityCosts(Cost)
    {
        if (Cost == none)
            return false;
        if (Cost.Class == class'X2AbilityCost_ActionPoints')
        {
            if (bHasCost || X2AbilityCost_ActionPoints(Cost).bMoveCost)
                return false;
            bHasCost = true;
        }
        else if (Cost.Class != class'X2AbilityCost_Ammo' && Cost.Class != class'X2AbilityCost_Charges')
            return false;
    }
    return bHasCost;
}

/** Validate a current self arm and its installed, same-weapon movement
 * reaction. The native ammo check also handles infinite-ammo pistols.
 * Never grant the future reserve or require a current hostile target.
 */
static function bool HasFundedSweepArm(XComGameState_Unit Soldier, const out AvailableAction Order, int Slot)
{
    local XComGameState_Ability Arm, Shot;
    local XComGameState_Item Item;
    local X2WeaponTemplate Weapon;
    local name Point;

    if (Soldier == none || `XCOMHISTORY == none || Slot != 0 || Order.bFreeAim
        || Order.AvailableCode != 'AA_Success' || !Order.bInputTriggered || Order.AvailableTargets.Length != 1
        || Order.AvailableTargets[0].PrimaryTarget.ObjectID != Soldier.ObjectID
        || Order.AvailableTargets[0].AdditionalTargets.Length != 0 || Order.AbilityObjectRef.ObjectID <= 0)
        return false;
    Arm = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Order.AbilityObjectRef.ObjectID));
    if (Arm == none || Arm.bRemoved || Arm.ObjectID != Order.AbilityObjectRef.ObjectID
        || Arm.OwnerStateObject.ObjectID != Soldier.ObjectID || Arm.SourceWeapon.ObjectID <= 0
        || class'APX_CombatPlanner'.default.OverwatchAbilities.Find(Arm.GetMyTemplateName()) == INDEX_NONE
        || !HasPreparationPointCost(Arm.GetMyTemplate()))
        return false;
    Item = Arm.GetSourceWeapon();
    if (Item == none || Item.bRemoved || Item.ObjectID != Arm.SourceWeapon.ObjectID
        || Item.OwnerStateObject.ObjectID != Soldier.ObjectID || Arm.GetMyTemplate().CanAfford(Arm, Soldier) != 'AA_Success')
        return false;
    Weapon = X2WeaponTemplate(Item.GetMyTemplate());
    if (Weapon == none)
        return false;
    Point = PreparationReservePoint(Arm.GetMyTemplate(), Weapon);
    if (Point == '' || Soldier.NumReserveActionPoints(Point) != 0)
        return false;
    Shot = class'APX_CombatPlanner'.static.ResolveStockReactionShot(Soldier, Arm);
    return Shot != none && !Shot.bRemoved && Shot.SourceWeapon.ObjectID == Item.ObjectID
        && Shot.GetSourceWeapon() == Item && MatchesPreparationReaction(Shot.GetMyTemplate(), Weapon, Point)
        && class'APX_SquadPlanner'.static.HasAmbushShotAmmo(Soldier, Shot, true);
}

/** Keep a compact distinction between reference slots, cached actions and partial reactions. */
private static function string DescribePreparationRead(string Detail, int AbilityCount, int ActionCount,
    optional int LimitedOptions, optional bool bIncludeCounts)
{
    local string LimitReason;

    if (!bIncludeCounts && AbilityCount <= PreparationReactionLimit && ActionCount <= PreparationActionLimit)
        return Detail;
    if (LimitedOptions != 0)
    {
        LimitReason = "reaction_limit_both";
        if (LimitedOptions == LosesWeaponAction)
            LimitReason = "reaction_limit_lost";
        else if (LimitedOptions == RetainsWeaponAction)
            LimitReason = "reaction_limit_retained";
        if (Detail == "no_supported_option")
            Detail = LimitReason;
        else
            Detail = Detail $ "." $ LimitReason;
    }
    return Detail $ ".refs" $ AbilityCount $ ".cache" $ ActionCount;
}

/** Separate native list sizes, input-triggered actions and eligible checks.
 * Prefix counts positions, find counts native queries, los counts tile probes.
 * The leading detail describes confirmed lanes separately from lookup status.
 */
private static function string DescribePreparationScan(string Detail, int AbilityCount, int ActionCount,
    const out PreparationScan Scan, int LimitedOptions, int LOSUsed)
{
    if (!Scan.bReaction && AbilityCount <= PreparationReactionLimit && ActionCount <= PreparationActionLimit)
        return Detail;
    Detail = DescribePreparationRead(Detail, AbilityCount, ActionCount, LimitedOptions, true);
    if (ActionCount > PreparationListLimit)
        return Detail $ ".input_unknown";
    return Detail $ ".input" $ Scan.Inputs $ ".ready" $ Scan.Ready $ ".check" $ Scan.Checked
        $ ".prefix" $ Scan.Prefix $ ".find" $ Scan.Grants.Length $ ".los" $ LOSUsed;
}

/** Availability includes passive and event-driven entries in the WOTC cache.
 * Charge the existing action budget only for supported input states. Never
 * use a partial list as proof that no stationary option would be lost.
 */
private static function bool IsPreparationInput(const out AvailableAction Candidate)
{
    return Candidate.bInputTriggered && !Candidate.bFreeAim
        && (Candidate.AvailableCode == 'AA_Success' || Candidate.AvailableCode == 'AA_NoTargets');
}

/** Do not spend the LOS budget twice on a repeated cache row. A no-target
 * entry cannot suppress the successful activation of a reserve action.
 */
private static function bool FirstPreparationInput(const out AvailableAction Candidate, out PreparationScan Scan)
{
    local int AbilityID;

    AbilityID = Candidate.AbilityObjectRef.ObjectID;
    if (AbilityID <= 0)
        return false;
    if (Candidate.AvailableCode == 'AA_Success')
    {
        if (Scan.CheckedReady.Find(AbilityID) != INDEX_NONE)
            return false;
        Scan.CheckedReady.AddItem(AbilityID);
    }
    else
    {
        if (Scan.CheckedNoTargets.Find(AbilityID) != INDEX_NONE)
            return false;
        Scan.CheckedNoTargets.AddItem(AbilityID);
    }
    return true;
}

/** Return the first failed prerequisite, or an empty string with a usable cache
 * and a local AP projection. Never read a second cache just to explain failure.
 */
private static function string ReadPreparationInputs(XComGameState_Unit Soldier, X2WeaponTemplate Weapon,
    int RemainingLOS, out array<name> PointsAfterBlue, out GameRulesCache_Unit Cache,
    out PreparationScan Scan, optional bool bStationary)
{
    local AvailableAction Candidate;

    if (Weapon == none)
        return "weapon_missing";
    if (Weapon.iRange < -1 || Weapon.iRange == 0)
        return "range_unsupported";
    if (`TACTICALRULES == none)
        return "rules_missing";
    if (RemainingLOS <= 0)
        return "los_budget";
    if (bStationary)
        PointsAfterBlue = Soldier.ActionPoints;
    else if (!class'APX_MissionPlanner'.static.ActionPointsAfterBlueMove(Soldier, PointsAfterBlue))
        return "blue_cost_unconfirmed";
    if (PointsAfterBlue.Length == 0)
        return "no_ap_after_blue";
    if (!`TACTICALRULES.GetGameRulesCache_Unit(Soldier.GetReference(), Cache))
        return "cache_unavailable";
    if (Cache.UnitObjectRef.ObjectID != Soldier.ObjectID
        || Cache.LastUpdateHistoryIndex != `XCOMHISTORY.GetCurrentHistoryIndex())
        return "stale_cache";
    if (Cache.AvailableActions.Length > PreparationListLimit)
        return DescribePreparationScan("cache_limit", Soldier.Abilities.Length, Cache.AvailableActions.Length, Scan, 0, 0);
    foreach Cache.AvailableActions(Candidate)
    {
        if (!Candidate.bInputTriggered)
            continue;
        Scan.Inputs += 1;
        if (Candidate.AvailableCode == 'AA_Success')
            Scan.Ready += 1;
        if (IsPreparationInput(Candidate))
            Scan.Eligible += 1;
    }
    if (Scan.Eligible > PreparationActionLimit)
        return DescribePreparationScan("action_limit", Soldier.Abilities.Length, Cache.AvailableActions.Length, Scan, 0, 0);
    return "";
}

/** Describe the sampled primary actions. A confirmed retained option can
 * coexist with an unconfirmed lane for a different, more expensive action.
 */
private static function string DescribePreparationOptions(int Options, int LaneCandidates)
{
    if (Options == (LosesWeaponAction | RetainsWeaponAction))
        return "lost_and_retained";
    if (Options == LosesWeaponAction)
    {
        if ((LaneCandidates & RetainsWeaponAction) != 0)
            return "lost_retained_unclear";
        return "lost";
    }
    if (Options == RetainsWeaponAction)
    {
        if ((LaneCandidates & LosesWeaponAction) != 0)
            return "retained_lost_unclear";
        return "retained";
    }
    if (LaneCandidates == (LosesWeaponAction | RetainsWeaponAction))
        return "both_lanes_unconfirmed";
    if (LaneCandidates == LosesWeaponAction)
        return "lost_lane_unconfirmed";
    if (LaneCandidates == RetainsWeaponAction)
        return "lane_unconfirmed";
    return "no_supported_option";
}

/** Classify the cost of the same installed primary action before and after the blue move. */
private static function int PreparationActionCost(XComGameState_Unit Soldier, XComGameState_Ability Ability,
    int PrimaryID, const out array<name> PointsAfterBlue)
{
    if (Ability == none || Ability.bRemoved || Ability.OwnerStateObject.ObjectID != Soldier.ObjectID
        || Ability.SourceWeapon.ObjectID != PrimaryID || !HasPreparationPointCost(Ability.GetMyTemplate())
        || !class'APX_MissionPlanner'.static.CanAttackWithActionPoints(Ability, Soldier, Soldier.ActionPoints))
        return 0;
    if (class'APX_MissionPlanner'.static.CanAttackWithActionPoints(Ability, Soldier, PointsAfterBlue))
        return RetainsWeaponAction;
    return LosesWeaponAction;
}

/** Reject a changed frame, stale owner or a replacement item. The ID in
 * the native action list alone does not establish a current equipment link.
 */
private static function bool CurrentPreparationRead(XComGameStateHistory History, int HistoryIndex,
    XComGameState Frame, XComGameState_Unit Soldier, XComGameState_Item Primary)
{
    return History != none && History == `XCOMHISTORY && Frame != none
        && History.GetCurrentHistoryIndex() == HistoryIndex
        && History.GetGameStateFromHistory(HistoryIndex) == Frame
        && Soldier != none && !Soldier.bRemoved && !Soldier.bRemovedFromPlay
        && History.GetGameStateForObjectID(Soldier.ObjectID) == Soldier
        && Primary != none && !Primary.bRemoved && Primary.ObjectID > 0
        && Primary.OwnerStateObject.ObjectID == Soldier.ObjectID
        && Soldier.GetItemInSlot(eInvSlot_PrimaryWeapon) == Primary;
}

/** Return primary-action flags, or -1 when no usable assessment is available.
 * A possible stationary reaction without a verified lane cannot authorize a move.
 * Keep independent, confirmed options while marking a partial assessment.
 */
private static function int ReadPreparationWeaponOptions(XComGameState_Unit Soldier, TTile Destination,
    const out array<StateObjectReference> Enemies, out int RemainingLOS,
    optional out string Observation, optional out int LaneCandidates,
    optional bool bStationary)
{
    local XComGameState_Item Primary;
    local X2WeaponTemplate Weapon;
    local GameRulesCache_Unit Cache;
    local AvailableAction Candidate;
    local XComGameState_Ability Ability, Shot;
    local X2AbilityTemplate Template;
    local array<name> PointsAfterBlue;
    local int Options, Option, LimitedOptions, Unconfirmed, HistoryIndex, InitialLOS;
    local name ReservePoint;
    local TTile Position;
    local PreparationScan Scan;
    local XComGameStateHistory History;
    local XComGameState Frame;

    Options = 0;
    LimitedOptions = 0;
    Unconfirmed = 0;
    LaneCandidates = 0;
    InitialLOS = RemainingLOS;
    History = `XCOMHISTORY;
    if (Soldier == none || History == none)
    {
        Observation = "state_missing";
        return -1;
    }
    HistoryIndex = History.GetCurrentHistoryIndex();
    Frame = History.GetGameStateFromHistory(HistoryIndex);
    Primary = Soldier.GetItemInSlot(eInvSlot_PrimaryWeapon);
    Weapon = none;
    if (Primary != none)
        Weapon = X2WeaponTemplate(Primary.GetMyTemplate());
    Observation = ReadPreparationInputs(Soldier, Weapon, RemainingLOS, PointsAfterBlue, Cache, Scan, bStationary);
    if (Observation != "")
        return -1;
    if (!CurrentPreparationRead(History, HistoryIndex, Frame, Soldier, Primary))
    {
        Observation = "stale_equipment_or_frame";
        return -1;
    }
    foreach Cache.AvailableActions(Candidate)
    {
        if (!IsPreparationInput(Candidate) || !FirstPreparationInput(Candidate, Scan))
            continue;
        Scan.Checked += 1;
        Ability = XComGameState_Ability(History.GetGameStateForObjectID(Candidate.AbilityObjectRef.ObjectID));
        if (Ability == none || Ability.ObjectID != Candidate.AbilityObjectRef.ObjectID)
            continue;
        Option = PreparationActionCost(Soldier, Ability, Primary.ObjectID, PointsAfterBlue);
        if (Option == 0 || (Options & Option) != 0)
            continue;
        Template = Ability.GetMyTemplate();
        Position = Soldier.TileLocation;
        if (Option == RetainsWeaponAction)
            Position = Destination;
        Shot = none;
        if (IsPreparationShot(Template, Weapon, false))
            Shot = Ability;
        else if (Candidate.AvailableCode == 'AA_Success')
        {
            ReservePoint = PreparationReservePoint(Template, Weapon);
            if (ReservePoint == '')
                continue;
            Shot = FindPreparationReaction(Soldier, ReservePoint, Primary.ObjectID, Weapon, Template, Scan);
            if (Shot == none)
            {
                Unconfirmed = Unconfirmed | Option;
                if (Scan.bLimit)
                    LimitedOptions = LimitedOptions | Option;
            }
            else
                Scan.ReactionLanes = Scan.ReactionLanes | Option;
        }
        if (Shot == none)
            continue;
        LaneCandidates = LaneCandidates | Option;
        if (HasPreparationWeaponLane(Soldier, Position, Shot, Weapon, Enemies, RemainingLOS))
            Options = Options | Option;
        if (RemainingLOS <= 0)
        {
            Observation = DescribePreparationScan("los_budget", Soldier.Abilities.Length,
                Cache.AvailableActions.Length, Scan, LimitedOptions, InitialLOS - RemainingLOS);
            return -1;
        }
    }
    if (!CurrentPreparationRead(History, HistoryIndex, Frame, Soldier, Primary))
    {
        Observation = "stale_equipment_or_frame";
        LaneCandidates = 0;
        return -1;
    }
    Observation = DescribePreparationOptions(Options, LaneCandidates);
    if (Unconfirmed != LimitedOptions)
        Observation = Observation $ ".reaction_unverified";
    Observation = DescribePreparationScan(Observation, Soldier.Abilities.Length, Cache.AvailableActions.Length,
        Scan, LimitedOptions, InitialLOS - RemainingLOS);
    if (Unconfirmed != 0 && LaneCandidates == 0)
        return -1;
    if (((Unconfirmed | Scan.ReactionLanes) & LosesWeaponAction) != 0 && (Options & LosesWeaponAction) == 0)
        Options = Options | UnverifiedStationaryAction;
    return Options;
}

/** Assess one current hostile using the same AP, primary and lane checks as
 * preparation. A partner stays at the actual tile and spends no movement AP.
 * Return 1 for a projected response, 0 for no supported lane, -1 if unknown.
 * This is neither a native target nor a promise of a reaction.
 */
static function int ContactResponse(XComGameState_Unit Soldier, TTile Position,
    int ContactID, bool bStationary, out int RemainingLOS)
{
    local StateObjectReference Focus;
    local array<StateObjectReference> Contacts;
    local int Options;

    if (Soldier == none || !Soldier.IsAbleToAct() || ContactID <= 0 || RemainingLOS <= 0
        || !class'APX_FullIntel'.default.EnableFullIntel
        || (bStationary && Position != Soldier.TileLocation))
        return -1;
    Focus.ObjectID = ContactID;
    Contacts.AddItem(Focus);
    Options = ReadPreparationWeaponOptions(Soldier, Position, Contacts, RemainingLOS,,, bStationary);
    if (Options < 0)
        return -1;
    if ((Options & RetainsWeaponAction) != 0)
        return 1;
    if ((Options & UnverifiedStationaryAction) != 0)
        return -1;
    return 0;
}

/** Require the owned primary and its actual ammunition or charge costs.
 * PreparationActionCost has already restricted the cost classes and AP types.
 * Only stock read-only affordability checks on friendly equipment run here.
 */
private static function bool OpeningShotReady(XComGameState_Unit Soldier, XComGameState_Item Primary,
    XComGameState_Ability Shot)
{
    local X2AbilityCost Cost;

    if (Primary.Ammo <= 0 || Shot.GetSourceWeapon() != Primary)
        return false;
    foreach Shot.GetMyTemplate().AbilityCosts(Cost)
    {
        if ((Cost.Class == class'X2AbilityCost_Ammo' || Cost.Class == class'X2AbilityCost_Charges')
            && Cost.CanAfford(Shot, Soldier) != 'AA_Success')
            return false;
    }
    return true;
}

/** Confirm that the equipped primary needed the entire actual AP pool.
 * The caller already proved affordability before the blue and loss after it.
 * A typed-point mismatch alone is not evidence of a full-cost shot.
 */
private static function int FullOpeningCost(XComGameState_Unit Soldier, XComGameState_Ability Shot)
{
    local X2AbilityCost Cost;
    local X2AbilityCost_ActionPoints Points;

    foreach Shot.GetMyTemplate().AbilityCosts(Cost)
    {
        Points = X2AbilityCost_ActionPoints(Cost);
        if (Points != none && Soldier.ActionPoints.Length >= 2
            && Points.GetPointCost(Shot, Soldier) == Soldier.ActionPoints.Length)
            return Soldier.ActionPoints.Length;
    }
    return 0;
}

/** The SDK pistol uses Quickdraw AP rather than the primary's typical cost.
 * Check the equipped copy, ordinary ammo and actual typed AP. This grants
 * only a geometric forecast, never a new native target or a future action.
 */
private static function X2WeaponTemplate OpeningPistol(XComGameState_Unit Soldier,
    XComGameState_Ability Shot, const out array<name> Points)
{
    local XComGameState_Item Item;
    local X2WeaponTemplate Weapon;
    local X2AbilityTemplate Template;

    if (Shot.GetMyTemplateName() != 'PistolStandardShot' || Shot.bRemoved
        || Shot.OwnerStateObject.ObjectID != Soldier.ObjectID)
        return none;
    Item = Soldier.GetItemInSlot(eInvSlot_SecondaryWeapon);
    if (Item == none || Item.bRemoved || Item.ObjectID <= 0 || Item.ObjectID != Shot.SourceWeapon.ObjectID
        || Item.OwnerStateObject.ObjectID != Soldier.ObjectID || Shot.GetSourceWeapon() != Item)
        return none;
    Template = Shot.GetMyTemplate();
    Weapon = X2WeaponTemplate(Item.GetMyTemplate());
    if (Weapon == none || Weapon.iRange < -1 || Weapon.iRange == 0
        || !IsPreparationShot(Template, Weapon, false) || Template.AbilityCosts.Length != 2
        || Template.AbilityCosts[0] == none || Template.AbilityCosts[1] == none
        || Template.AbilityCosts[0].Class != class'X2AbilityCost_QuickdrawActionPoints'
        || Template.AbilityCosts[1].Class != class'X2AbilityCost_Ammo'
        || !OpeningShotReady(Soldier, Item, Shot)
        || !class'APX_MissionPlanner'.static.CanAttackWithActionPoints(Shot, Soldier, Points))
        return none;
    return Weapon;
}

/** One bit per possible direct target (at most four). Read each
 * friendly cache once. AA_NoTargets can support a forecast only. A reaction
 * reservation is not a direct shot. Return -1 on incomplete or stale input,
 * ignoring LostCost. On success LostCost reports a full AP cost given up
 * on a projected line to the first threat, within the same ray budget.
 */
static function int OpeningShotLanes(XComGameState_Unit Soldier, TTile Position,
    const out array<StateObjectReference> Threats, bool bStationary, out int RemainingLOS,
    optional out int LostCost, optional out int ReserveCost)
{
    local XComGameStateHistory History;
    local XComGameState Frame;
    local XComGameState_Item Primary;
    local X2WeaponTemplate Weapon, Source;
    local XComGameState_Ability Shot;
    local GameRulesCache_Unit Cache;
    local AvailableAction Candidate;
    local PreparationScan Scan;
    local array<name> Points;
    local array<StateObjectReference> Focus;
    local int HistoryIndex, Index, Lanes, Option;

    LostCost = 0;
    ReserveCost = 0;
    History = `XCOMHISTORY;
    if (History == none || !class'APX_FullIntel'.default.EnableFullIntel
        || Soldier == none || !Soldier.IsAbleToAct() || (bStationary && Soldier.TileLocation != Position)
        || Threats.Length == 0 || Threats.Length > 4)
        return -1;
    HistoryIndex = History.GetCurrentHistoryIndex();
    Frame = History.GetGameStateFromHistory(HistoryIndex);
    Primary = Soldier.GetItemInSlot(eInvSlot_PrimaryWeapon);
    if (!CurrentPreparationRead(History, HistoryIndex, Frame, Soldier, Primary))
        return -1;
    Weapon = X2WeaponTemplate(Primary.GetMyTemplate());
    if (ReadPreparationInputs(Soldier, Weapon, RemainingLOS, Points, Cache, Scan, bStationary) != "")
        return -1;
    Focus.Length = 1;
    foreach Cache.AvailableActions(Candidate)
    {
        if (!IsPreparationInput(Candidate) || !FirstPreparationInput(Candidate, Scan))
            continue;
        Shot = XComGameState_Ability(History.GetGameStateForObjectID(Candidate.AbilityObjectRef.ObjectID));
        if (Shot == none || Shot.ObjectID != Candidate.AbilityObjectRef.ObjectID)
            return -1;
        if (Shot.SourceWeapon.ObjectID == Primary.ObjectID)
        {
            Option = PreparationActionCost(Soldier, Shot, Primary.ObjectID, Points);
            if (Option == 0 || !IsPreparationShot(Shot.GetMyTemplate(), Weapon, false)
                || !OpeningShotReady(Soldier, Primary, Shot))
                continue;
            if (Option == LosesWeaponAction)
            {
                // ReserveCost is the option of retaining this loaded weapon
                // for a partner's contact. LostCost needs a specific lane.
                if (LostCost == 0 && FullOpeningCost(Soldier, Shot) > 0)
                {
                    ReserveCost = Soldier.ActionPoints.Length;
                    if (RemainingLOS <= 0)
                        return -1;
                    Focus[0] = Threats[0];
                    if (HasPreparationWeaponLane(Soldier, Position, Shot, Weapon, Focus, RemainingLOS))
                        LostCost = Soldier.ActionPoints.Length;
                }
                continue;
            }
            Source = Weapon;
        }
        else
        {
            Source = OpeningPistol(Soldier, Shot, Points);
            if (Source == none)
                continue;
        }
        for (Index = 0; Index < Threats.Length; ++Index)
        {
            if ((Lanes & (1 << Index)) != 0)
                continue;
            if (RemainingLOS <= 0)
                return -1;
            Focus[0] = Threats[Index];
            if (HasPreparationWeaponLane(Soldier, Position, Shot, Source, Focus, RemainingLOS))
                Lanes = Lanes | (1 << Index);
        }
    }
    if (!CurrentPreparationRead(History, HistoryIndex, Frame, Soldier, Primary))
        return -1;
    return Lanes;
}

/** Prefer preserving a useful stationary option when the moving ally retains its own.
 * Pass both reads to the ordinary comparison as well as the separate short route trace.
 */
private static function bool PreservesPreparationAction(XComGameState_Unit Preparer, TTile Destination,
    XComGameState_Unit Alternate, TTile AlternateDestination, const out array<StateObjectReference> Enemies,
    out int RemainingLOS, optional out string WeaponEvidence)
{
    local int FirstOptions, AlternateOptions;
    local string FirstRead, OtherRead;

    FirstOptions = ReadPreparationWeaponOptions(Preparer, Destination, Enemies, RemainingLOS, FirstRead);
    WeaponEvidence = AppendPreparationPair("", Preparer.ObjectID, Alternate.ObjectID, FirstRead, "unchecked");
    if (FirstOptions < 0 || (FirstOptions & LosesWeaponAction) == 0)
        return false;
    AlternateOptions = ReadPreparationWeaponOptions(Alternate, AlternateDestination, Enemies, RemainingLOS, OtherRead);
    WeaponEvidence = AppendPreparationPair("", Preparer.ObjectID, Alternate.ObjectID, FirstRead, OtherRead);
    return AlternateOptions == RetainsWeaponAction;
}

/** Keep the initial checks and always the most recent pair. Once the trace
 * exceeds 256 characters, replace the previous tail and mark omitted checks.
 * The two IDs belong to the stationary and moving allies in that order.
 */
private static function string AppendPreparationPair(string Prior, int StationaryID, int MovingID,
    string StationaryRead, string MovingRead)
{
    local int Cut;
    local string Detail;

    Detail = "s" $ StationaryID $ "." $ StationaryRead $ "/m" $ MovingID $ "." $ MovingRead;
    if (Prior == "")
        return Detail;
    Cut = InStr(Prior, ",...,");
    if (Cut == INDEX_NONE && Len(Prior) > 256)
        Cut = InStr(Prior, ",", true);
    if (Cut != INDEX_NONE)
        return Left(Prior, Cut) $ ",...," $ Detail;
    return Prior $ "," $ Detail;
}

/** Test the current pair and, only if one member would move, the pair after
 * the ordinary opening. An unrelated opener leaves both footprints intact.
 */
private static function bool SharesFieldThroughOpening(OwnPosition Stationary, OwnPosition Nearby,
    int OpenerID, TTile OpeningDestination, const out array<PoisonEnvelope> Envelopes, bool bApproachPairs)
{
    if (Stationary.UnitID == Nearby.UnitID
        || !SharesPoisonField(Stationary.Tile, Nearby.Tile, Envelopes, bApproachPairs))
        return false;
    if (Stationary.UnitID == OpenerID && OpeningDestination != Stationary.Tile)
        return SharesPoisonField(OpeningDestination, Nearby.Tile, Envelopes, bApproachPairs);
    if (Nearby.UnitID == OpenerID && OpeningDestination != Nearby.Tile)
        return SharesPoisonField(Stationary.Tile, OpeningDestination, Envelopes, bApproachPairs);
    return true;
}

/** Order the local snapshot (at most twelve allies) before any budgeted
 * probes. Native history iteration must not decide ties or who gets an extra slot.
 */
private static function OrderPreparationPositions(out array<OwnPosition> Positions)
{
    local OwnPosition Swap;
    local int FirstIndex, SecondIndex;

    for (FirstIndex = 0; FirstIndex < Positions.Length; ++FirstIndex)
    {
        for (SecondIndex = FirstIndex + 1; SecondIndex < Positions.Length; ++SecondIndex)
        {
            if (Positions[FirstIndex].UnitID <= Positions[SecondIndex].UnitID)
                continue;
            Swap = Positions[FirstIndex];
            Positions[FirstIndex] = Positions[SecondIndex];
            Positions[SecondIndex] = Swap;
        }
    }
}

/** Cache the complete current-tile result, including missing evidence. Never
 * reuse it for a hypothetical destination or outside this formation scan.
 */
private static function ShortWeaponRead ReadShortWeaponOnce(XComGameState_Unit Soldier,
    const out array<StateObjectReference> Enemies, out int RemainingLOS, out array<ShortWeaponRead> Reads)
{
    local int Index;
    local ShortWeaponRead Row;

    Index = Reads.Find('UnitID', Soldier.ObjectID);
    if (Index != INDEX_NONE)
        return Reads[Index];
    Row.UnitID = Soldier.ObjectID;
    Row.Options = ReadPreparationWeaponOptions(Soldier, Soldier.TileLocation, Enemies, RemainingLOS,
        Row.Detail, Row.Lanes);
    Reads.AddItem(Row);
    return Row;
}

/** Collect every threatened, action-preserving orientation in ID order.
 * A possible mobile action can gain its lane at the destination. An unknown
 * stationary reaction cannot be discarded. Return one entry per distinct
 * mover in MoverIDs regardless of the number of shooters it could protect.
 */
private static function bool CollectShortPreparationPairs(XComGameState_Unit Opener,
    TTile OpeningDestination, const out array<OwnPosition> Positions,
    const out array<PoisonEnvelope> Envelopes, const out array<StateObjectReference> Enemies,
    out int RemainingLOS, out array<ShortPair> Pairs, out array<int> MoverIDs,
    out string Gate, out string PairTrace, optional bool bApproachPairs)
{
    local OwnPosition Stationary, Nearby;
    local XComGameState_Unit Shooter, Partner;
    local array<ShortWeaponRead> Reads;
    local ShortWeaponRead FixedRead, MobileRead;
    local ShortPair CandidatePair;
    local bool bSharedPair, bBluePartner, bOptionsUnavailable;
    local bool bShooterLaneUnconfirmed, bPartnerLosesAction, bNoPartnerOption;

    PairTrace = "";
    Pairs.Length = 0;
    MoverIDs.Length = 0;
    foreach Positions(Stationary)
    {
        if (RemainingLOS <= 0)
            break;
        Shooter = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Stationary.UnitID));
        if (Shooter == none || !Shooter.IsAbleToAct())
            continue;
        foreach Positions(Nearby)
        {
            if (!SharesFieldThroughOpening(Stationary, Nearby, Opener.ObjectID, OpeningDestination,
                Envelopes, bApproachPairs))
                continue;
            bSharedPair = true;
            Partner = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Nearby.UnitID));
            if (!CanPrepareWithBlue(Opener, Partner))
                continue;
            bBluePartner = true;
            FixedRead = ReadShortWeaponOnce(Shooter, Enemies, RemainingLOS, Reads);
            if (FixedRead.Options < 0 || (FixedRead.Options & LosesWeaponAction) == 0)
            {
                PairTrace = AppendPreparationPair(PairTrace, Stationary.UnitID, Nearby.UnitID,
                    FixedRead.Detail, "unchecked");
                if (FixedRead.Options < 0 || (FixedRead.Options & UnverifiedStationaryAction) != 0)
                    bOptionsUnavailable = true;
                else if ((FixedRead.Lanes & LosesWeaponAction) != 0)
                    bShooterLaneUnconfirmed = true;
                break;
            }
            MobileRead = ReadShortWeaponOnce(Partner, Enemies, RemainingLOS, Reads);
            PairTrace = AppendPreparationPair(PairTrace, Stationary.UnitID, Nearby.UnitID,
                FixedRead.Detail, MobileRead.Detail);
            if (MobileRead.Options < 0 || (MobileRead.Options & UnverifiedStationaryAction) != 0)
                bOptionsUnavailable = true;
            else if ((MobileRead.Options & LosesWeaponAction) != 0)
                bPartnerLosesAction = true;
            else if ((MobileRead.Lanes & RetainsWeaponAction) == 0)
                bNoPartnerOption = true;
            else
            {
                CandidatePair.Shooter = Stationary;
                CandidatePair.MoverID = Nearby.UnitID;
                Pairs.AddItem(CandidatePair);
                if (MoverIDs.Find(Nearby.UnitID) == INDEX_NONE)
                    MoverIDs.AddItem(Nearby.UnitID);
            }
            if (RemainingLOS <= 0)
                break;
        }
    }
    if (Pairs.Length > 0 && RemainingLOS > 0)
        return true;
    if (RemainingLOS <= 0)
        Gate = "los_budget";
    else if (bOptionsUnavailable)
        Gate = "weapon_options_unconfirmed";
    else if (bPartnerLosesAction)
        Gate = "partner_action_loss";
    else if (bNoPartnerOption)
        Gate = "partner_post_blue_option_not_observed";
    else if (bShooterLaneUnconfirmed)
        Gate = "shooter_lane_unconfirmed";
    else if (bBluePartner)
        Gate = "shooter_ap_loss_not_observed";
    else if (bSharedPair)
        Gate = "partner_blue_not_observed";
    else
        Gate = "shared_pair_not_observed";
    return false;
}

/** Return the first (lowest ID) eligible shooter actually separated by this
 * mover's sampled tile. Zero excludes tiles that only help unrelated allies.
 */
private static function int SplitPreparationShooter(int MoverID, TTile Tile,
    const out array<ShortPair> Pairs, const out array<PoisonEnvelope> Envelopes, bool bApproachPairs)
{
    local ShortPair CandidatePair;

    foreach Pairs(CandidatePair)
    {
        if (CandidatePair.MoverID == MoverID
            && !SharesPoisonField(CandidatePair.Shooter.Tile, Tile, Envelopes, bApproachPairs))
            return CandidatePair.Shooter.UnitID;
    }
    return 0;
}

/** Read one mover's share of the native cache. The three output arrays use the
 * same index. Return sampled slots including rejections, or INDEX_NONE for a
 * missing cache. The caller charges each mover only once.
 */
private static function int CollectShortPreparationTiles(XComGameState_Unit Partner,
    int MaxSteps, int Allowance, int CurrentPairs, const out array<OwnPosition> Positions,
    const out array<PoisonEnvelope> Envelopes, const out array<ShortPair> Pairs, bool bApproachPairs,
    out array<TTile> Destinations, out array<int> Reductions, out array<int> ShooterIDs)
{
    local XGUnit Visualizer;
    local array<TTile> Reachable;
    local TTile Tile;
    local int Sample, Count, ShooterID, Reduction;

    Destinations.Length = 0;
    Reductions.Length = 0;
    ShooterIDs.Length = 0;
    if (Partner == none || MaxSteps <= 0 || Allowance <= 0)
        return INDEX_NONE;
    Visualizer = XGUnit(Partner.GetVisualizer());
    if (Visualizer == none || Visualizer.m_kReachableTilesCache == none)
        return INDEX_NONE;
    Visualizer.m_kReachableTilesCache.UpdateTileCacheIfNeeded();
    Visualizer.m_kReachableTilesCache.GetAllPathableTiles(Reachable,
        FMin(Visualizer.GetMobility(), float(MaxSteps) * class'XComWorldData'.const.WORLD_StepSize_3D_Diagonal
            / class'XComWorldData'.const.WORLD_StepSize));
    Count = Min(Allowance, Reachable.Length);
    for (Sample = 0; Sample < Count; ++Sample)
    {
        Tile = Reachable[(Sample * (Reachable.Length - 1)) / Max(1, Count - 1)];
        if (Tile == Partner.TileLocation
            || Abs(Tile.X - Partner.TileLocation.X) > MaxSteps
            || Abs(Tile.Y - Partner.TileLocation.Y) > MaxSteps)
            continue;
        ShooterID = SplitPreparationShooter(Partner.ObjectID, Tile, Pairs, Envelopes, bApproachPairs);
        if (ShooterID <= 0)
            continue;
        Reduction = CurrentPairs - CountPotentialPairs(Positions, Envelopes, Partner.ObjectID, Tile, bApproachPairs);
        if (Reduction <= 0)
            continue;
        Destinations.AddItem(Tile);
        Reductions.AddItem(Reduction);
        ShooterIDs.AddItem(ShooterID);
    }
    return Count;
}

/** Divide 48 sample slots among distinct movers in ascending ID order. Carry
 * unused slots forward. Rank valid splits by squad reduction, then position
 * gain. The first mover wins exact ties. No path is built in this pass.
 */
private static function bool SelectShortPreparationTile(const out array<OwnPosition> Positions,
    const out array<PoisonEnvelope> Envelopes, const out array<ShortPair> Pairs,
    const out array<int> MoverIDs, bool bApproachPairs, int MaxSteps,
    APX_RouteTempo RouteTempo, int CurrentTurn, APX_ExplosiveCoverKnowledge ExplosionSnapshot,
    out ShortChoice Choice, out int EndpointsChecked, out string Gate)
{
    local OwnPosition EntryPosition;
    local XComGameState_Unit Candidate;
    local array<TTile> Destinations;
    local array<int> Reductions;
    local array<int> ShooterIDs;
    local TTile CandidateGoal;
    local float Gain;
    local int CurrentPairs, RemainingMovers, Sampled, Index, Slots;
    local bool bMissingCache;

    Gate = "pair_splitting_endpoint_not_sampled";
    EndpointsChecked = INDEX_NONE;
    Choice.Mover = none;
    Choice.Reduction = 0;
    Slots = 48;
    RemainingMovers = MoverIDs.Length;
    if (RemainingMovers <= 0 || Positions.Length < 2)
        return false;
    CurrentPairs = CountPotentialPairs(Positions, Envelopes, 0, Positions[0].Tile, bApproachPairs);
    foreach Positions(EntryPosition)
    {
        if (RemainingMovers <= 0 || MoverIDs.Find(EntryPosition.UnitID) == INDEX_NONE)
            continue;
        Candidate = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(EntryPosition.UnitID));
        Sampled = CollectShortPreparationTiles(Candidate, MaxSteps, Slots / RemainingMovers, CurrentPairs,
            Positions, Envelopes, Pairs, bApproachPairs, Destinations, Reductions, ShooterIDs);
        RemainingMovers -= 1;
        if (Sampled == INDEX_NONE)
        {
            bMissingCache = true;
            continue;
        }
        Slots -= Sampled;
        EndpointsChecked = 48 - Slots;
        if (Destinations.Length == 0)
            continue;
        Index = class'APX_MissionPlanner'.static.RankShortPreparationTile(Candidate, Destinations,
            Reductions, RouteTempo, CurrentTurn, Gain, CandidateGoal, ExplosionSnapshot, Gate);
        if (Index == INDEX_NONE || Reductions[Index] < Choice.Reduction
            || (Reductions[Index] == Choice.Reduction && Gain <= Choice.Gain))
            continue;
        Choice.Mover = Candidate;
        Choice.ShooterID = ShooterIDs[Index];
        Choice.Destination = Destinations[Index];
        Choice.Goal = CandidateGoal;
        Choice.Reduction = Reductions[Index];
        Choice.Gain = Gain;
    }
    if (Choice.Mover == none && bMissingCache)
        Gate = "native_tiles_unconfirmed";
    return Choice.Mover != none;
}

/** Re-read the selected action at the actual native endpoint. Cached
 * current-tile evidence never authorizes this step. Charge only residual LOS.
 */
private static function bool ConfirmShortPreparationAction(XComGameState_Unit Partner,
    TTile Destination, const out array<StateObjectReference> Enemies, out int RemainingLOS,
    out string Gate, out string WeaponEvidence)
{
    local int PartnerOptions;
    local string EndpointRead;

    Gate = "partner_retained_action_unconfirmed";
    PartnerOptions = ReadPreparationWeaponOptions(Partner, Destination, Enemies, RemainingLOS, EndpointRead);
    WeaponEvidence = WeaponEvidence @ "short_weapon_endpoint=m" $ Partner.ObjectID $ "." $ EndpointRead;
    if (PartnerOptions == RetainsWeaponAction)
        return true;
    if (RemainingLOS <= 0)
        Gate = "los_budget";
    else if (PartnerOptions >= 0 && (PartnerOptions & UnverifiedStationaryAction) == 0)
        Gate = "partner_retained_action_not_observed";
    return false;
}

/** Propose one short alternative from the existing snapshot and residual work.
 * The moving partner must retain a confirmed primary attack/reaction lane at
 * the chosen endpoint using only the remaining shared LOS budget. The
 * controller still checks visit policy, full contact/exposure and score
 * against the actual opener. If no pair remains in current throw range, allow
 * a conservative one-move reach estimate for the same search and comparison.
 */
static function bool FindShortPreparation(XComGameState_Unit Opener,
    const out array<StateObjectReference> Enemies, int HistoryIndex, int MaxSteps,
    APX_RouteTempo RouteTempo, int CurrentTurn, out int RemainingLOS, out int RemainingConcealment,
    out XComGameState_Unit Partner, out array<TTile> Path, out float Score, out TTile Goal, out int ShooterID,
    TTile OpeningDestination, optional APX_ExplosiveCoverKnowledge ExplosionSnapshot,
    optional out string Gate, optional out int EndpointsChecked, optional out int ApproachFallback,
    optional out string WeaponEvidence)
{
    local array<PoisonEnvelope> Envelopes;
    local array<OwnPosition> Positions;
    local array<ShortPair> Pairs;
    local array<int> MoverIDs;
    local ShortChoice Choice;
    local bool bFoundPairs;
    local string PairTrace;

    WeaponEvidence = "";
    Partner = none;
    ShooterID = 0;
    Path.Length = 0;
    Score = 0.0;
    EndpointsChecked = INDEX_NONE;
    ApproachFallback = 0;
    Gate = "search_budget";
    if (MaxSteps <= 0)
        return false;
    Gate = "los_budget";
    if (RemainingLOS <= 0)
        return false;
    Gate = "poison_unconfirmed";
    if (!CollectPoisonEnvelopes(Opener, HistoryIndex, Enemies, Envelopes, true))
        return false;
    Gate = "formation_unconfirmed";
    if (!CollectOwnPositions(Opener, Positions))
        return false;
    OrderPreparationPositions(Positions);
    bFoundPairs = CollectShortPreparationPairs(Opener, OpeningDestination, Positions, Envelopes, Enemies,
        RemainingLOS, Pairs, MoverIDs, Gate, PairTrace);
    if (!bFoundPairs && Gate == "shared_pair_not_observed")
    {
        ApproachFallback = 1;
        bFoundPairs = CollectShortPreparationPairs(Opener, OpeningDestination, Positions, Envelopes, Enemies,
            RemainingLOS, Pairs, MoverIDs, Gate, PairTrace, true);
    }
    if (PairTrace != "")
        WeaponEvidence = "short_weapon_pairs=" $ PairTrace;
    if (!bFoundPairs)
        return false;
    WeaponEvidence = WeaponEvidence @ "short_pair_movers=" $ MoverIDs.Length;
    if (!SelectShortPreparationTile(Positions, Envelopes, Pairs, MoverIDs, ApproachFallback > 0,
        MaxSteps, RouteTempo, CurrentTurn, ExplosionSnapshot, Choice, EndpointsChecked, Gate))
        return false;
    Partner = Choice.Mover;
    ShooterID = Choice.ShooterID;
    WeaponEvidence = WeaponEvidence @ "short_pair_pick=s" $ ShooterID $ ".m" $ Partner.ObjectID
        @ "short_pair_reduction=" $ Choice.Reduction @ "short_pair_gain=" $ Choice.Gain;
    if (!class'APX_MissionPlanner'.static.BuildShortPreparationPath(Partner, Choice.Destination,
        MaxSteps, RemainingConcealment, Path, Gate))
        return false;
    Gate = "native_blue_rejected";
    if (!IsPreparationBlue(Opener, Partner, Path))
        return false;
    if (!ConfirmShortPreparationAction(Partner, Choice.Destination, Enemies, RemainingLOS, Gate, WeaponEvidence))
    {
        Path.Length = 0;
        return false;
    }
    Gate = "history_changed";
    if (`XCOMHISTORY.GetCurrentHistoryIndex() != HistoryIndex)
        return false;
    Goal = Choice.Goal;
    Score = class'APX_MissionPlanner'.static.ScoreOrdinaryRouteCandidate(Choice.Gain);
    Gate = "proposed";
    return true;
}

/** Resolve the first failed gate of a short proposal after it reached the controller.
 * A candidate that never reached retry keeps the original visit/score distinction.
 */
static function string ShortPreparationOutcome(string RetryStage, float OrdinaryScore,
    bool bCompared, bool bChosen, int AlternateChoice, string ComparisonReason)
{
    if (RetryStage == "not_attempted")
    {
        if (OrdinaryScore <= 2.0)
            return "retry_score";
        return "retry_visit_policy";
    }
    if (RetryStage != "clear")
        return "retry_" $ RetryStage;
    if (!bCompared)
        return "final_visit_policy";
    if (AlternateChoice > 0)
        return "alternate_ranked_first";
    if (bChosen)
        return "selected";
    if (InStr(ComparisonReason, "no_competitive_reduction ") == 0)
        return "comparison_rank";
    return ComparisonReason;
}

/** Format one result for the chosen route. Absence of sampling is distinct from a zero-sized sample.
 * Observed describes a decision gate, sampled a bounded negative, and unverified a missing proof.
 */
static function string DescribeShortPreparation(string Gate, int EndpointsChecked)
{
    local string Certainty, Evidence;

    Certainty = "observed";
    if (InStr(Gate, "unconfirmed") != INDEX_NONE || Gate == "history_changed" || Gate == "los_budget"
        || Gate == "no_clear_blue_alternative" || Gate == "retry_invalid_context"
        || Gate == "retry_history_changed" || Gate == "retry_contact_rejected"
        || Gate == "no_confirmed_persistent_poison" || Gate == "own_formation_unverified"
        || Gate == "native_blue_unavailable" || Gate == "path_concealment_world_unavailable"
        || Gate == "path_concealment_path_traversal_unknown"
        || InStr(Gate, "path_concealment_decision_budget") == 0
        || InStr(Gate, "path_concealment_native_los_budget") == 0
        || InStr(Gate, "path_concealment_detector_sample_limit") == 0
        || InStr(Gate, "path_concealment_path_sample_limit") == 0)
        Certainty = "unverified";
    else if (InStr(Gate, "_not_observed") != INDEX_NONE || InStr(Gate, "endpoint_") != INDEX_NONE
        || Gate == "partner_action_loss")
        Certainty = "sampled";
    Evidence = "short_partner_gate=" $ Gate @ "short_partner_certainty=" $ Certainty;
    if (EndpointsChecked >= 0)
        Evidence = Evidence @ "short_partner_endpoints_checked=" $ EndpointsChecked;
    return Evidence;
}

/** Break a tie in qualified pair counts. A triple requires at least three
 * pairs. Only a smaller verified peak can override the ordinary route on
 * geometric grounds. At an equal peak, retain the existing action check.
 * Incomplete coverage cannot promote an alternate. Spend no LOS on geometry.
 */
private static function bool PreferAlternatePreparation(const out array<OwnPosition> Positions,
    const out array<PoisonEnvelope> Envelopes, int PreparedPairs, int IncompleteSources,
    XComGameState_Unit Preparer, TTile Destination, XComGameState_Unit Alternate, TTile AlternateDestination,
    const out array<StateObjectReference> Enemies, out int RemainingLOS, out string Reason)
{
    local int FirstPeak, AlternatePeak;
    local bool bPreserves;
    local string WeaponEvidence;

    if (PreparedPairs >= 3)
    {
        Reason = Reason @ "field_first_unit=" $ Preparer.ObjectID @ "field_alternate_unit=" $ Alternate.ObjectID;
        if (IncompleteSources > 0)
        {
            Reason = Reason @ "field_choice=unknown_sources";
            return false;
        }
        if (Positions.Length * Positions.Length * Envelopes.Length > PreparationCenterLimit)
        {
            Reason = Reason @ "field_choice=center_limit";
            return false;
        }
        FirstPeak = PeakPoisonExposure(Positions, Envelopes, Preparer.ObjectID, Destination);
        AlternatePeak = PeakPoisonExposure(Positions, Envelopes, Alternate.ObjectID, AlternateDestination);
        if (FirstPeak < 2 || AlternatePeak < 2)
        {
            Reason = Reason @ "field_choice=unknown_geometry";
            return false;
        }
        Reason = Reason @ "field_peak_first=" $ FirstPeak @ "field_peak_alternate=" $ AlternatePeak;
        if (AlternatePeak < FirstPeak)
        {
            Reason = Reason @ "field_choice=alternate";
            return true;
        }
        if (AlternatePeak > FirstPeak)
        {
            Reason = Reason @ "field_choice=first";
            return false;
        }
        Reason = Reason @ "field_choice=equal";
    }
    if (RemainingLOS <= 0)
        return false;
    bPreserves = PreservesPreparationAction(Preparer, Destination, Alternate, AlternateDestination, Enemies,
        RemainingLOS, WeaponEvidence);
    if (bPreserves)
        Reason = Reason @ "primary_action_preserved=true" @ "ordinary_losing_unit=" $ Preparer.ObjectID;
    Reason = Reason @ "primary_weapon_pair=" $ WeaponEvidence;
    return bPreserves;
}

/** Compare verified routes using the same threat scope as the short search. */
static function bool ComparePreparation(XComGameState_Unit Opener,
    const out array<TTile> OpeningPath, float OpeningScore,
    XComGameState_Unit Preparer, const out array<TTile> PreparationPath,
    float OrdinaryScore, const out array<StateObjectReference> Enemies,
    int HistoryIndex, out float Score, out string Reason,
    optional XComGameState_Unit Alternate, optional const out array<TTile> AlternatePath,
    optional float AlternateOrdinaryScore, optional out int RemainingLOS, optional out int iUseAlternate,
    optional int ShooterID, optional bool bApproachPairs)
{
    local array<PoisonEnvelope> Envelopes;
    local array<OwnPosition> Positions;
    local int CurrentPairs, OpeningPairs, PreparedPairs, PreparedOpeningPairs, OpenerIndex;
    local TTile Destination, OpeningDestination, AlternateDestination;
    local float AlternateScore;
    local int IncompleteSources;
    local XComGameStateHistory History;
    local XComGameState Frame;

    Score = -10000.0;
    iUseAlternate = 0;
    Reason = "no_clear_blue_alternative";
    if (Opener == none || Preparer == none || `XCOMHISTORY == none || `XWORLD == none
        || OpeningPath.Length < 2 || PreparationPath.Length < 2 || PreparationPath.Length > 64
        || OpeningPath[0] != Opener.TileLocation || PreparationPath[0] != Preparer.TileLocation
        || `XCOMHISTORY.GetCurrentHistoryIndex() != HistoryIndex)
        return false;
    History = `XCOMHISTORY;
    Frame = History.GetGameStateFromHistory(HistoryIndex);
    Reason = "native_blue_unavailable";
    if (!IsPreparationBlue(Opener, Preparer, PreparationPath))
        return false;
    Reason = "no_confirmed_persistent_poison";
    if (!CollectPoisonEnvelopes(Opener, HistoryIndex, Enemies, Envelopes, bApproachPairs, IncompleteSources))
        return false;
    Reason = "own_formation_unverified";
    if (!CollectOwnPositions(Opener, Positions))
        return false;
    OpeningDestination = OpeningPath[OpeningPath.Length - 1];
    CurrentPairs = CountPotentialPairs(Positions, Envelopes, 0, Opener.TileLocation, bApproachPairs);
    OpeningPairs = CountPotentialPairs(Positions, Envelopes, Opener.ObjectID, OpeningDestination, bApproachPairs);
    Destination = PreparationPath[PreparationPath.Length - 1];
    PreparedPairs = CountPotentialPairs(Positions, Envelopes, Preparer.ObjectID, Destination, bApproachPairs);
    PreparedOpeningPairs = INDEX_NONE;
    if (ShooterID > 0 && ShooterID != Opener.ObjectID && Preparer.ObjectID != Opener.ObjectID)
    {
        // Project both endpoints only in the local array. The controller will
        // reevaluate the next decision from the native position after the blue.
        OpenerIndex = Positions.Find('UnitID', Opener.ObjectID);
        if (OpenerIndex == INDEX_NONE)
            return false;
        Positions[OpenerIndex].Tile = OpeningDestination;
        PreparedOpeningPairs = CountPotentialPairs(Positions, Envelopes, Preparer.ObjectID, Destination, bApproachPairs);
    }
    if (`XCOMHISTORY.GetCurrentHistoryIndex() != HistoryIndex)
    {
        Reason = "history_changed";
        return false;
    }
    Score = ScorePreparation(CurrentPairs, OpeningPairs, PreparedPairs, OrdinaryScore, OpeningScore, PreparedOpeningPairs);
    Reason = "pairs_current=" $ CurrentPairs @ "pairs_opening=" $ OpeningPairs
        @ "pairs_prepared=" $ PreparedPairs @ "envelopes=" $ Envelopes.Length
        @ "ordinary_score=" $ OrdinaryScore @ "opening_score=" $ OpeningScore;
    if (PreparedOpeningPairs >= 0)
        Reason = Reason @ "pairs_after_both=" $ PreparedOpeningPairs;
    if (Score <= OpeningScore)
    {
        Reason = "no_competitive_reduction " $ Reason;
        return false;
    }
    if (ShooterID <= 0 && Alternate != none && Alternate.ObjectID != Preparer.ObjectID
        && (RemainingLOS > 0 || PreparedPairs >= 3) && IsPreparationBlue(Opener, Alternate, AlternatePath))
    {
        AlternateDestination = AlternatePath[AlternatePath.Length - 1];
        AlternateScore = ScorePreparation(CurrentPairs, OpeningPairs, PreparedPairs, AlternateOrdinaryScore, OpeningScore);
        if (AlternateScore > OpeningScore
            && CountPotentialPairs(Positions, Envelopes, Alternate.ObjectID, AlternateDestination) == PreparedPairs)
        {
            if (PreferAlternatePreparation(Positions, Envelopes, PreparedPairs, IncompleteSources,
                Preparer, Destination, Alternate, AlternateDestination, Enemies, RemainingLOS, Reason))
            {
                iUseAlternate = 1;
                Score = AlternateScore;
                Reason = Reason @ "alternate_ordinary_score=" $ AlternateOrdinaryScore;
            }
        }
    }
    if (History != `XCOMHISTORY || History.GetCurrentHistoryIndex() != HistoryIndex
        || Frame == none || History.GetGameStateFromHistory(HistoryIndex) != Frame)
    {
        iUseAlternate = 0;
        Score = -10000.0;
        Reason = "history_changed";
        return false;
    }
    Reason = "prepared " $ Reason @ "preparation_score=" $ Score;
    return true;
}
