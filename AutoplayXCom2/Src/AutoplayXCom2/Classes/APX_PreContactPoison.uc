/** Bounded current-position preparation before an ordinary contact-opening move.
 * No enemy action state, future AI decision, native attack preview or new path
 * search. A nominal shared-field possibility is not a predicted hit.
 */
class APX_PreContactPoison extends Object;

/** Supported installed, persistent poison cylinder and its current caster. */
struct PoisonEnvelope
{
    var vector CasterMeters;
    var float ThrowMeters;
    var float RadiusMeters;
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

/** Same-level, point-footprint midpoint sample of a potential poison field.
 * Coordinates are meters from current native tiles. No assertion about
 * legal aim, projectile arc, LOS, immunities, cooldown or future motion.
 */
static function bool CanSharePoisonMidpoint(vector FirstMeters, vector SecondMeters,
    vector CasterMeters, bool bSameLevel, float RadiusMeters, float ThrowMeters)
{
    local vector Delta, Midpoint;

    if (!bSameLevel || RadiusMeters <= 0.0 || ThrowMeters <= 0.0)
        return false;
    Delta = FirstMeters - SecondMeters;
    if (Delta.X * Delta.X + Delta.Y * Delta.Y > Square(2.0 * RadiusMeters))
        return false;
    Midpoint = (FirstMeters + SecondMeters) * 0.5;
    return VSizeSq(Midpoint - CasterMeters) <= Square(ThrowMeters);
}

/** Risk benefit is bounded, competes with the actual ordinary proposal score.
 * Require fewer pairs than BOTH the present formation and projected opener.
 * A move with inadequate ordinary value or a tie cannot replace the opener.
 */
static function float ScorePreparation(int CurrentPairs, int OpeningPairs,
    int PreparedPairs, float OrdinaryScore, float OpeningScore)
{
    local int Reduction;
    local float Value;

    Reduction = Min(CurrentPairs, OpeningPairs) - PreparedPairs;
    if (PreparedPairs < 0 || Reduction <= 0 || OrdinaryScore <= 2.0)
        return -10000.0;
    Value = OrdinaryScore + FMin(22.0, float(Reduction) * 13.0);
    if (Value <= OpeningScore)
        return -10000.0;
    return Value;
}

/** Read-only, bounded use of the already acquired contact snapshot.
 * Limit 16 enemies, 32 confirmed envelopes, and each reader's existing
 * 128 installed rows. Any overflow aborts preparation, not ordinary travel.
 */
private static function bool CollectPoisonEnvelopes(XComGameState_Unit Observer,
    int HistoryIndex, const out array<StateObjectReference> Enemies,
    out array<PoisonEnvelope> Envelopes)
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

/** Count each own pair at most once, even with multiple poison abilities.
 * The only hypothetical change is a candidate's own endpoint. No live state
 * is mutated. At most 66 pairs * 32 envelopes per comparison.
 */
private static function int CountPotentialPairs(const out array<OwnPosition> Positions,
    const out array<PoisonEnvelope> Envelopes, int MovingID, TTile Destination)
{
    local int FirstIndex, SecondIndex, Count;
    local TTile FirstTile, SecondTile;
    local vector FirstMeters, SecondMeters;
    local PoisonEnvelope Envelope;

    for (FirstIndex = 0; FirstIndex < Positions.Length; ++FirstIndex)
    {
        FirstTile = Positions[FirstIndex].Tile;
        if (Positions[FirstIndex].UnitID == MovingID)
            FirstTile = Destination;
        FirstMeters = `XWORLD.GetPositionFromTileCoordinates(FirstTile)
            * class'XComWorldData'.const.WORLD_UNITS_TO_METERS_MULTIPLIER;
        for (SecondIndex = FirstIndex + 1; SecondIndex < Positions.Length; ++SecondIndex)
        {
            SecondTile = Positions[SecondIndex].Tile;
            if (Positions[SecondIndex].UnitID == MovingID)
                SecondTile = Destination;
            if (FirstTile.Z != SecondTile.Z)
                continue;
            SecondMeters = `XWORLD.GetPositionFromTileCoordinates(SecondTile)
                * class'XComWorldData'.const.WORLD_UNITS_TO_METERS_MULTIPLIER;
            foreach Envelopes(Envelope)
            {
                if (CanSharePoisonMidpoint(FirstMeters, SecondMeters, Envelope.CasterMeters,
                    true, Envelope.RadiusMeters, Envelope.ThrowMeters))
                {
                    ++Count;
                    break;
                }
            }
        }
    }
    return Count;
}

/** Compare one already-qualified alternative with the final ordinary opener.
 * All paths are native proposals from the same decision. Return only an
 * improved competing score and explanation; caller retains final move gate.
 */
static function bool ComparePreparation(XComGameState_Unit Opener,
    const out array<TTile> OpeningPath, float OpeningScore,
    XComGameState_Unit Preparer, const out array<TTile> PreparationPath,
    float OrdinaryScore, const out array<StateObjectReference> Enemies,
    int HistoryIndex, out float Score, out string Reason)
{
    local array<PoisonEnvelope> Envelopes;
    local array<OwnPosition> Positions;
    local int CurrentPairs, OpeningPairs, PreparedPairs;
    local XGUnit Visualizer;
    local float Cost;

    Score = -10000.0;
    Reason = "no_clear_blue_alternative";
    if (Opener == none || Preparer == none || `XCOMHISTORY == none || `XWORLD == none
        || OpeningPath.Length < 2 || PreparationPath.Length < 2 || PreparationPath.Length > 64
        || OpeningPath[0] != Opener.TileLocation || PreparationPath[0] != Preparer.TileLocation
        || `XCOMHISTORY.GetCurrentHistoryIndex() != HistoryIndex)
        return false;
    Reason = "native_blue_unavailable";
    if (!Preparer.IsAlive() || Preparer.bRemovedFromPlay || !Preparer.IsAbleToAct()
        || Preparer.GetAssociatedPlayerID() != Opener.GetAssociatedPlayerID()
        || (Preparer.ObjectID != Opener.ObjectID && !Opener.IsFriendlyUnit(Preparer))
        || Preparer.NumActionPoints() < 2
        || Preparer.NumActionPoints('standard') < 2 || Preparer.NumActionPointsForMoving() < 2
        || !class'APX_MissionPlanner'.static.HasLegalMove(Preparer)
        || class'APX_HazardKnowledge'.static.NeedsPoisonEscape(Preparer))
        return false;
    Visualizer = XGUnit(Preparer.GetVisualizer());
    if (Visualizer == none || Visualizer.m_kReachableTilesCache == none)
        return false;
    Cost = Visualizer.m_kReachableTilesCache.GetPathCostToTile(
        PreparationPath[PreparationPath.Length - 1]);
    if (Cost < 0.0 || Cost > Visualizer.GetMobility())
        return false;
    Reason = "no_confirmed_persistent_poison";
    if (!CollectPoisonEnvelopes(Opener, HistoryIndex, Enemies, Envelopes))
        return false;
    Reason = "own_formation_unverified";
    if (!CollectOwnPositions(Opener, Positions))
        return false;
    CurrentPairs = CountPotentialPairs(Positions, Envelopes, 0, Opener.TileLocation);
    OpeningPairs = CountPotentialPairs(Positions, Envelopes, Opener.ObjectID,
        OpeningPath[OpeningPath.Length - 1]);
    PreparedPairs = CountPotentialPairs(Positions, Envelopes, Preparer.ObjectID,
        PreparationPath[PreparationPath.Length - 1]);
    if (`XCOMHISTORY.GetCurrentHistoryIndex() != HistoryIndex)
    {
        Reason = "history_changed";
        return false;
    }
    Score = ScorePreparation(CurrentPairs, OpeningPairs, PreparedPairs, OrdinaryScore, OpeningScore);
    Reason = "pairs_current=" $ CurrentPairs @ "pairs_opening=" $ OpeningPairs
        @ "pairs_prepared=" $ PreparedPairs @ "envelopes=" $ Envelopes.Length
        @ "ordinary_score=" $ OrdinaryScore @ "opening_score=" $ OpeningScore;
    if (Score <= OpeningScore)
    {
        Reason = "no_competitive_reduction " $ Reason;
        return false;
    }
    Reason = "prepared " $ Reason @ "preparation_score=" $ Score;
    return true;
}
