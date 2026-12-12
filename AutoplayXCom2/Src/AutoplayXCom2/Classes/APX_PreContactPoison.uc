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
 * 128 installed rows. Any overflow aborts preparation, not ordinary travel.
 */
private static function bool CollectPoisonEnvelopes(XComGameState_Unit Observer,
    int HistoryIndex, const out array<StateObjectReference> Enemies,
    out array<PoisonEnvelope> Envelopes, optional bool bReadApproach)
{
    local StateObjectReference Ref;
    local XComGameState_Unit Enemy;
    local array<int> AbilityIDs, SourceIDs, Status;
    local array<float> Values;
    local int Index, Start;
    local PoisonEnvelope Envelope;

    Envelopes.Length = 0;
    if (Observer == none || `XCOMHISTORY == none || `XWORLD == none
        || Enemies.Length < 1 || Enemies.Length > 16)
        return false;
    foreach Enemies(Ref)
    {
        if (`XCOMHISTORY.GetCurrentHistoryIndex() != HistoryIndex)
            return false;
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
        if (Enemy == none || !Enemy.IsAlive() || Enemy.IsIncapacitated()
            || Enemy.bRemovedFromPlay || Enemy.UnitSize != 1
            || !Observer.IsEnemyUnit(Enemy)
            || class'APX_CombatPlanner'.static.IsReclaimableControlledSquadmate(Observer, Enemy)
            || `XWORLD.IsTileOutOfRange(Enemy.TileLocation))
            continue;
        if (!class'APX_UnitStats'.static.ReadUnitPoisonFields(`XCOMHISTORY,
            HistoryIndex, Observer.ObjectID, Enemy.ObjectID, AbilityIDs, SourceIDs, Values, Status)
            || SourceIDs.Length != AbilityIDs.Length
            || Values.Length != AbilityIDs.Length * class'APX_UnitStats'.const.PoisonFactCount
            || Values.Length != Status.Length)
            continue;
        for (Index = 0; Index < AbilityIDs.Length; ++Index)
        {
            Start = Index * class'APX_UnitStats'.const.PoisonFactCount;
            if (!HasPersistentPoisonRow(Values, Status, Start, SourceIDs[Index]))
                continue;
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

/** Inspect a bounded prefix for one reserve. The caller distinguishes a truncated miss. */
private static function XComGameState_Ability FindPreparationReaction(XComGameState_Unit Soldier,
    name ReservePoint, int WeaponID, X2WeaponTemplate Weapon)
{
    local StateObjectReference Ref;
    local XComGameState_Ability Shot;
    local int Checked;

    if (ReservePoint == '')
        return none;
    Checked = 0;
    foreach Soldier.Abilities(Ref)
    {
        if (Checked >= PreparationReactionLimit)
            break;
        ++Checked;
        Shot = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
        if (Shot == none || Shot.bRemoved || Shot.OwnerStateObject.ObjectID != Soldier.ObjectID
            || Shot.SourceWeapon.ObjectID != WeaponID)
            continue;
        if (MatchesPreparationReaction(Shot.GetMyTemplate(), Weapon, ReservePoint))
            return Shot;
    }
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

/** Keep a compact distinction between reference slots, cached actions and partial reactions. */
private static function string DescribePreparationRead(string Detail, int AbilityCount, int ActionCount,
    optional int LimitedOptions)
{
    local string LimitReason;

    if (AbilityCount <= PreparationReactionLimit && ActionCount <= PreparationActionLimit)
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

/** Return the first failed prerequisite, or an empty string with a usable cache
 * and a local AP projection. Never read a second cache just to explain failure.
 */
private static function string ReadPreparationInputs(XComGameState_Unit Soldier, X2WeaponTemplate Weapon,
    int RemainingLOS, out array<name> PointsAfterBlue, out GameRulesCache_Unit Cache)
{
    if (Weapon == none)
        return "weapon_missing";
    if (Weapon.iRange < -1 || Weapon.iRange == 0)
        return "range_unsupported";
    if (`TACTICALRULES == none)
        return "rules_missing";
    if (RemainingLOS <= 0)
        return "los_budget";
    if (!class'APX_MissionPlanner'.static.ActionPointsAfterBlueMove(Soldier, PointsAfterBlue))
        return "blue_cost_unconfirmed";
    if (PointsAfterBlue.Length == 0)
        return "no_ap_after_blue";
    if (!`TACTICALRULES.GetGameRulesCache_Unit(Soldier.GetReference(), Cache))
        return "cache_unavailable";
    if (Cache.AvailableActions.Length > PreparationActionLimit)
        return DescribePreparationRead("action_limit", Soldier.Abilities.Length, Cache.AvailableActions.Length);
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

/** Return primary-action flags, or -1 when no usable assessment is available.
 * A truncated stationary reaction blocks movement even with a proven mobile shot.
 * LaneCandidates uses the same flags for supported actions before the geometry check.
 * Observation describes this read only, including failure before the first probe.
 */
private static function int ReadPreparationWeaponOptions(XComGameState_Unit Soldier, TTile Destination,
    const out array<StateObjectReference> Enemies, out int RemainingLOS,
    optional out string Observation, optional out int LaneCandidates)
{
    local XComGameState_Item Primary;
    local X2WeaponTemplate Weapon;
    local GameRulesCache_Unit Cache;
    local AvailableAction Candidate;
    local XComGameState_Ability Ability, Shot;
    local X2AbilityTemplate Template;
    local array<name> PointsAfterBlue;
    local int Options, Option, LimitedOptions;
    local name ReservePoint;
    local TTile Position;

    Options = 0;
    LimitedOptions = 0;
    LaneCandidates = 0;
    Primary = Soldier.GetItemInSlot(eInvSlot_PrimaryWeapon);
    Weapon = none;
    if (Primary != none)
        Weapon = X2WeaponTemplate(Primary.GetMyTemplate());
    Observation = ReadPreparationInputs(Soldier, Weapon, RemainingLOS, PointsAfterBlue, Cache);
    if (Observation != "")
        return -1;
    foreach Cache.AvailableActions(Candidate)
    {
        if (!Candidate.bInputTriggered || Candidate.bFreeAim
            || (Candidate.AvailableCode != 'AA_Success' && Candidate.AvailableCode != 'AA_NoTargets'))
            continue;
        Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Candidate.AbilityObjectRef.ObjectID));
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
            Shot = FindPreparationReaction(Soldier, ReservePoint, Primary.ObjectID, Weapon);
            if (Shot == none && Soldier.Abilities.Length > PreparationReactionLimit)
                LimitedOptions = LimitedOptions | Option;
        }
        if (Shot == none)
            continue;
        LaneCandidates = LaneCandidates | Option;
        if (HasPreparationWeaponLane(Soldier, Position, Shot, Weapon, Enemies, RemainingLOS))
            Options = Options | Option;
        if (RemainingLOS <= 0)
        {
            Observation = DescribePreparationRead("los_budget", Soldier.Abilities.Length,
                Cache.AvailableActions.Length, LimitedOptions);
            return -1;
        }
    }
    Observation = DescribePreparationRead(DescribePreparationOptions(Options, LaneCandidates),
        Soldier.Abilities.Length, Cache.AvailableActions.Length, LimitedOptions);
    if (LimitedOptions != 0 && LaneCandidates == 0)
        return -1;
    if ((LimitedOptions & LosesWeaponAction) != 0 && (Options & LosesWeaponAction) == 0)
        Options = Options | UnverifiedStationaryAction;
    return Options;
}

/** Prefer preserving a useful stationary option when the moving ally retains its own. */
private static function bool PreservesPreparationAction(XComGameState_Unit Preparer, TTile Destination,
    XComGameState_Unit Alternate, TTile AlternateDestination, const out array<StateObjectReference> Enemies,
    out int RemainingLOS)
{
    local int FirstOptions, AlternateOptions;

    FirstOptions = ReadPreparationWeaponOptions(Preparer, Destination, Enemies, RemainingLOS);
    if (FirstOptions < 0 || (FirstOptions & LosesWeaponAction) == 0)
        return false;
    AlternateOptions = ReadPreparationWeaponOptions(Alternate, AlternateDestination, Enemies, RemainingLOS);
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

/** Select a threatened pair that would still share the field after the opener.
 * The ordinary mover can be outside the pair.
 * The moving partner needs native blue AP, a supported post-blue action
 * and no equivalent loss in place. Its destination lane is checked later.
 * On failure, return the furthest completed prerequisite or the missing evidence that limited it.
 */
private static function XComGameState_Unit FindShortPreparationPartner(XComGameState_Unit Opener,
    TTile OpeningDestination,
    const out array<OwnPosition> Positions, const out array<PoisonEnvelope> Envelopes,
    const out array<StateObjectReference> Enemies, out int RemainingLOS, out TTile ShooterTile,
    out int ShooterID, out string Gate, out string PairTrace, optional bool bApproachPairs)
{
    local OwnPosition Stationary, Nearby;
    local XComGameState_Unit Shooter, Partner;
    local int Options, PartnerOptions, LaneCandidates;
    local string ShooterRead, PartnerRead;
    local bool bCheckedShooter, bSharedPair, bBluePartner, bOptionsUnavailable;
    local bool bShooterLaneUnconfirmed, bPartnerLosesAction, bNoPartnerOption;

    PairTrace = "";
    foreach Positions(Stationary)
    {
        if (RemainingLOS <= 0)
            break;
        Shooter = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Stationary.UnitID));
        if (Shooter == none || !Shooter.IsAbleToAct())
            continue;
        bCheckedShooter = false;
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
            if (!bCheckedShooter)
            {
                Options = ReadPreparationWeaponOptions(Shooter, Stationary.Tile, Enemies, RemainingLOS,
                    ShooterRead, LaneCandidates);
                if (Options < 0 || (Options & LosesWeaponAction) == 0)
                {
                    PairTrace = AppendPreparationPair(PairTrace, Stationary.UnitID, Nearby.UnitID,
                        ShooterRead, "unchecked");
                    if (Options < 0 || (Options & UnverifiedStationaryAction) != 0)
                        bOptionsUnavailable = true;
                    else if ((LaneCandidates & LosesWeaponAction) != 0)
                        bShooterLaneUnconfirmed = true;
                    break;
                }
                bCheckedShooter = true;
            }
            PartnerOptions = ReadPreparationWeaponOptions(Partner, Nearby.Tile, Enemies, RemainingLOS,
                PartnerRead, LaneCandidates);
            PairTrace = AppendPreparationPair(PairTrace, Stationary.UnitID, Nearby.UnitID, ShooterRead, PartnerRead);
            // Moving can open a lane. It cannot create a supported post-blue
            // action in the same snapshot used for the mandatory endpoint check.
            if (PartnerOptions < 0 || (PartnerOptions & UnverifiedStationaryAction) != 0)
                bOptionsUnavailable = true;
            else if ((PartnerOptions & LosesWeaponAction) != 0)
                bPartnerLosesAction = true;
            else if ((LaneCandidates & RetainsWeaponAction) == 0)
                bNoPartnerOption = true;
            else
            {
                ShooterTile = Stationary.Tile;
                ShooterID = Stationary.UnitID;
                return Partner;
            }
            if (RemainingLOS <= 0)
                break;
        }
    }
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
    return none;
}

/** Sample the native blue cache for one partner. Each returned endpoint splits
 * the pair and reduces the squad's shared-field count at the current snapshot.
 * Count sampled slots, including rejected endpoints. An unreadable cache leaves the count unavailable.
 */
private static function bool CollectShortPreparationTiles(XComGameState_Unit Partner,
    TTile ShooterTile, int MaxSteps, const out array<OwnPosition> Positions,
    const out array<PoisonEnvelope> Envelopes, out array<TTile> Destinations, out int EndpointsChecked,
    optional bool bApproachPairs)
{
    local XGUnit Visualizer;
    local array<TTile> Reachable;
    local TTile Tile;
    local int Sample, Count, CurrentPairs;

    Destinations.Length = 0;
    EndpointsChecked = INDEX_NONE;
    Visualizer = XGUnit(Partner.GetVisualizer());
    if (Visualizer == none || Visualizer.m_kReachableTilesCache == none || MaxSteps <= 0)
        return false;
    CurrentPairs = CountPotentialPairs(Positions, Envelopes, 0, ShooterTile, bApproachPairs);
    Visualizer.m_kReachableTilesCache.UpdateTileCacheIfNeeded();
    Visualizer.m_kReachableTilesCache.GetAllPathableTiles(Reachable,
        FMin(Visualizer.GetMobility(), float(MaxSteps) * class'XComWorldData'.const.WORLD_StepSize_3D_Diagonal
            / class'XComWorldData'.const.WORLD_StepSize));
    Count = Min(48, Reachable.Length);
    EndpointsChecked = Count;
    for (Sample = 0; Sample < Count; ++Sample)
    {
        Tile = Reachable[(Sample * (Reachable.Length - 1)) / Max(1, Count - 1)];
        if (Tile == Partner.TileLocation
            || Abs(Tile.X - Partner.TileLocation.X) > MaxSteps
            || Abs(Tile.Y - Partner.TileLocation.Y) > MaxSteps
            || SharesPoisonField(ShooterTile, Tile, Envelopes, bApproachPairs)
            || CountPotentialPairs(Positions, Envelopes, Partner.ObjectID, Tile, bApproachPairs) >= CurrentPairs)
            continue;
        Destinations.AddItem(Tile);
    }
    return Destinations.Length > 0;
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
    local array<TTile> Destinations;
    local TTile ShooterTile;
    local int PartnerOptions;
    local string PairTrace, EndpointRead;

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
    Partner = FindShortPreparationPartner(Opener, OpeningDestination, Positions, Envelopes, Enemies,
        RemainingLOS, ShooterTile, ShooterID, Gate, PairTrace);
    if (Partner == none && Gate == "shared_pair_not_observed")
    {
        ApproachFallback = 1;
        Partner = FindShortPreparationPartner(Opener, OpeningDestination, Positions, Envelopes, Enemies,
            RemainingLOS, ShooterTile, ShooterID, Gate, PairTrace, true);
    }
    if (PairTrace != "")
        WeaponEvidence = "short_weapon_pairs=" $ PairTrace;
    if (Partner == none)
        return false;
    if (!CollectShortPreparationTiles(Partner, ShooterTile, MaxSteps, Positions, Envelopes,
        Destinations, EndpointsChecked, ApproachFallback > 0))
    {
        Gate = "pair_splitting_endpoint_not_sampled";
        if (EndpointsChecked == INDEX_NONE)
            Gate = "native_tiles_unconfirmed";
        return false;
    }
    if (!class'APX_MissionPlanner'.static.ChooseShortPreparationPath(Partner, Destinations,
        MaxSteps, RouteTempo, CurrentTurn, RemainingConcealment, Path, Score, Goal, ExplosionSnapshot, Gate))
        return false;
    Gate = "native_blue_rejected";
    if (!IsPreparationBlue(Opener, Partner, Path))
        return false;
    // No equivalent loss at the old tile is not evidence that the actual
    // endpoint retains an attack. Reuse the native-cost/lane reader once,
    // without restoring any of the LOS allowance already spent on the pair.
    Gate = "partner_retained_action_unconfirmed";
    PartnerOptions = ReadPreparationWeaponOptions(Partner, Path[Path.Length - 1], Enemies, RemainingLOS, EndpointRead);
    WeaponEvidence = WeaponEvidence @ "short_weapon_endpoint=m" $ Partner.ObjectID $ "." $ EndpointRead;
    if (PartnerOptions != RetainsWeaponAction)
    {
        if (RemainingLOS <= 0)
            Gate = "los_budget";
        else if (PartnerOptions >= 0 && (PartnerOptions & UnverifiedStationaryAction) == 0)
            Gate = "partner_retained_action_not_observed";
        Path.Length = 0;
        Score = 0.0;
        return false;
    }
    Gate = "history_changed";
    if (`XCOMHISTORY.GetCurrentHistoryIndex() != HistoryIndex)
        return false;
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

    Score = -10000.0;
    iUseAlternate = 0;
    Reason = "no_clear_blue_alternative";
    if (Opener == none || Preparer == none || `XCOMHISTORY == none || `XWORLD == none
        || OpeningPath.Length < 2 || PreparationPath.Length < 2 || PreparationPath.Length > 64
        || OpeningPath[0] != Opener.TileLocation || PreparationPath[0] != Preparer.TileLocation
        || `XCOMHISTORY.GetCurrentHistoryIndex() != HistoryIndex)
        return false;
    Reason = "native_blue_unavailable";
    if (!IsPreparationBlue(Opener, Preparer, PreparationPath))
        return false;
    Reason = "no_confirmed_persistent_poison";
    if (!CollectPoisonEnvelopes(Opener, HistoryIndex, Enemies, Envelopes, bApproachPairs))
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
    if (ShooterID <= 0 && Alternate != none && Alternate.ObjectID != Preparer.ObjectID && RemainingLOS > 0
        && IsPreparationBlue(Opener, Alternate, AlternatePath))
    {
        AlternateDestination = AlternatePath[AlternatePath.Length - 1];
        AlternateScore = ScorePreparation(CurrentPairs, OpeningPairs, PreparedPairs, AlternateOrdinaryScore, OpeningScore);
        if (AlternateScore > OpeningScore
            && CountPotentialPairs(Positions, Envelopes, Alternate.ObjectID, AlternateDestination) == PreparedPairs)
        {
            if (PreservesPreparationAction(Preparer, Destination, Alternate, AlternateDestination, Enemies, RemainingLOS))
            {
                iUseAlternate = 1;
                Score = AlternateScore;
                Reason = Reason @ "primary_action_preserved=true"
                    @ "ordinary_losing_unit=" $ Preparer.ObjectID @ "alternate_ordinary_score=" $ AlternateOrdinaryScore;
            }
        }
        if (`XCOMHISTORY.GetCurrentHistoryIndex() != HistoryIndex)
        {
            iUseAlternate = 0;
            Score = -10000.0;
            Reason = "history_changed";
            return false;
        }
    }
    Reason = "prepared " $ Reason @ "preparation_score=" $ Score;
    return true;
}
