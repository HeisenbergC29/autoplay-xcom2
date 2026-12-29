// Current-state contact envelope for native, already-known tactical actors.
// -1 UNKNOWN; 0 CLEAR at the explicitly declared CURRENT movement horizon;
//  1 CAUTION (real known source of possible detection/fire).
// No future movement prediction, RNG sampling, forced native LOS, or hidden AP.
class APX_ContactEnvelope extends Object config(AutoplayXCom2)
    dependson(X2GameRulesetVisibilityDataStructures, XGTacticalGameCoreNativeBase, X2GameRuleset);

var config int MaxGroups;
var config int MaxMembers;
// Snapshot cardinality is distinct from the number of detector/tile checks.
var config int MaxDetectors;
var config int MaxRoutineDetectorChecks;
var config int MaxTiles;
var config int MaxLOS;
var config float CautionRoutePenalty;
var config float UnknownRoutePenalty;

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

/** Identify a single other local, functional soldier. A split squad or a
 * concealed supporter is outside the two-person reposition comparison.
 */
private static function XComGameState_Unit LanePartner(XComGameState_Unit Soldier)
{
    local XComGameState_Unit Member, Partner;
    local int PlayerID;

    PlayerID = Soldier.GetAssociatedPlayerID();
    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Member)
    {
        if (Member == Soldier || !class'APX_SquadPlanner'.static.IsLocalSoldier(Member, PlayerID))
            continue;
        if (Partner != none || Member.IsConcealed() || Member.UnitSize != 1)
            return none;
        Partner = Member;
    }
    return Partner;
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

/** Sample half a move, one move and both lateral variants. Compare both
 * friendly positions against identical samples. The enemy might stay put.
 */
private static function int SharedSegment(TTile Origin, TTile Destination, TTile Support,
    TTile EnemyTile, float Advance, float Sight, float PartnerSight, out int RemainingLOS,
    out string Detail)
{
    local int Index, SharedNow, SharedAfter, AloneNow, AloneAfter;
    local vector StartPoint, Direction, Point;
    local TTile Sample;
    local bool bNow, bAfter, bSupport;

    StartPoint = `XWORLD.GetPositionFromTileCoordinates(EnemyTile);
    Direction = Normal(`XWORLD.GetPositionFromTileCoordinates(Destination) - StartPoint);
    if (RemainingLOS < 12 || Advance <= 0.0)
        return 0;
    for (Index = 0; Index < 4; ++Index)
    {
        Point = StartPoint + Direction * Advance;
        if (Index == 0)
            Point = StartPoint + Direction * (Advance * 0.5);
        if (Index == 2)
        {
            Point.X += Direction.Y * 192.0;
            Point.Y -= Direction.X * 192.0;
        }
        if (Index == 3)
        {
            Point.X -= Direction.Y * 192.0;
            Point.Y += Direction.X * 192.0;
        }
        Sample = `XWORLD.GetTileCoordinatesFromPosition(Point);
        if (`XWORLD.IsTileOutOfRange(Sample))
            continue;
        RemainingLOS -= 3;
        bNow = SharedRay(Origin, Sample, Sight);
        bAfter = SharedRay(Destination, Sample, Sight);
        bSupport = SharedRay(Support, Sample, PartnerSight);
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
        @ "alone_now=" $ AloneNow @ "alone_after=" $ AloneAfter;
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
    local XComGameState_Unit Partner, Enemy;
    local StateObjectReference Ref;
    local int Choice, Preference;
    local float Sight, PartnerSight, Mobility;
    local string Detail;

    if (Soldier == none || Shot == none || `XWORLD == none || `XCOMHISTORY == none
        || !class'APX_FullIntel'.default.EnableFullIntel || `XCOMHISTORY.GetCurrentHistoryIndex() != HistoryIndex
        || Soldier.IsConcealed() || Soldier.UnitSize != 1 || KnownUnits.Length > 8
        || RemainingDetectors < KnownUnits.Length || RemainingLOS < 12 * KnownUnits.Length)
        return 0;
    Partner = LanePartner(Soldier);
    if (Partner == none)
        return 0;
    Sight = SharedSight(Soldier, Shot);
    PartnerSight = SharedSight(Partner, PartnerReaction(Partner));
    if (Sight <= 0.0 || PartnerSight <= 0.0)
    {
        Evidence $= " shared_gate=unavailable_reaction";
        return 0;
    }
    Evidence $= " supporter=" $ Partner.ObjectID;
    foreach KnownUnits(Ref)
    {
        --RemainingDetectors;
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
        if (Enemy == none || !Soldier.IsEnemyUnit(Enemy) || Enemy.IsCivilian()
            || !Enemy.IsAlive() || Enemy.IsIncapacitated() || Enemy.UnitSize != 1
            || class'APX_CombatPlanner'.static.IsReclaimableControlledSquadmate(Soldier, Enemy)
            || VerifiedMeleeContactGroup(Enemy, HistoryIndex) == none)
            continue;
        Mobility = Enemy.GetCurrentStat(eStat_Mobility);
        Detail = "no_projection";
        Choice = SharedSegment(Soldier.TileLocation, Destination, Partner.TileLocation, Enemy.TileLocation,
            `METERSTOUNITS(Mobility), Sight, PartnerSight, RemainingLOS, Detail);
        Evidence $= " enemy=" $ Enemy.ObjectID @ Detail;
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
