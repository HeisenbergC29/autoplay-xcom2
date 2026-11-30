// Read-only estimate of dangerous exploding cover near a proposed move tile.
// Uses stock destruction extents and known enemy weapon/ability templates.
// No enemy AP, ammo, aim rolls, cooldowns or hidden AI actions are inspected.
class APX_ExplosiveCoverKnowledge extends Object;

// Owned by one synchronous controller decision; empty results also spend the scan.
var private XComGameStateHistory SnapshotHistory;
var private int SnapshotIndex, SnapshotPlayerID;
var private array<TTile> SnapshotBounds;

/** Return the current local XCOM owner for this observer, or zero if this
 * unit or its tactical world cannot supply current player-visible evidence.
 */
static function int ReadyExplosionPlayerID(XComGameState_Unit Observer, XComGameStateHistory History)
{
    local int PlayerID;

    if (History == none || `XWORLD == none || `TACTICALRULES == none
        || Observer == none || Observer.bRemoved || Observer.bRemovedFromPlay
        || Observer.ObjectID <= 0 || Observer.GetTeam() != eTeam_XCom
        || History.GetGameStateForObjectID(Observer.ObjectID) != Observer)
        return 0;
    PlayerID = Observer.GetAssociatedPlayerID();
    if (PlayerID <= 0 || PlayerID != `TACTICALRULES.GetLocalClientPlayerObjectID())
        return 0;
    return PlayerID;
}

/** Copy the local player's positive blast boxes into one planner's working set.
 * A standalone caller gets a fresh bounded read. Within a decision the first
 * valid observer pays for the scan, even if no ready object was found. A changed
 * history or owner cannot inherit that evidence or reset its inspection budget.
 */
static function ReadDecisionExplosionBounds(XComGameState_Unit Observer,
    out array<TTile> Bounds, optional APX_ExplosiveCoverKnowledge Snapshot)
{
    local XComGameStateHistory History;
    local int PlayerID;

    if (Snapshot == none)
    {
        CollectReadyExplosionBounds(Observer, Bounds);
        return;
    }
    Bounds.Length = 0;
    History = `XCOMHISTORY;
    PlayerID = ReadyExplosionPlayerID(Observer, History);
    if (PlayerID <= 0)
        return;
    if (Snapshot.SnapshotHistory == none)
    {
        Snapshot.SnapshotHistory = History;
        Snapshot.SnapshotIndex = History.GetCurrentHistoryIndex();
        Snapshot.SnapshotPlayerID = PlayerID;
        CollectReadyExplosionBounds(Observer, Snapshot.SnapshotBounds);
    }
    if (Snapshot.SnapshotHistory == `XCOMHISTORY && Snapshot.SnapshotPlayerID == PlayerID
        && Snapshot.SnapshotIndex == History.GetCurrentHistoryIndex())
        Bounds = Snapshot.SnapshotBounds;
}

static function bool BlastExtentsContain(int X, int Y, int Z,
    int MinX, int MinY, int MinZ, int MaxX, int MaxY, int MaxZ)
{
    return X >= MinX && X <= MaxX && Y >= MinY && Y <= MaxY
        && Z >= MinZ && Z <= MaxZ;
}

static function bool FutureBlastStillPossible(int Health, bool bDestroyed,
    bool bDead, bool bDestructionStarted)
{
    return Health > 0 && !bDestroyed && !bDead && !bDestructionStarted;
}

/** Return the destructible ID referenced by both ends of a current stock fuse.
 * Zero means the effect supplies no evidence of a pending detonation.
 */
static function int ActiveDestructionFuseTarget(XComGameState_Effect EffectState)
{
    local int TargetID;

    if (EffectState == none || EffectState.bRemoved || EffectState.iTurnsRemaining <= 0
        || EffectState.ApplyEffectParameters.EffectRef.LookupType != TELT_PersistantEffect
        || EffectState.ApplyEffectParameters.EffectRef.SourceTemplateName != 'X2Effect_DelayedDestruction')
        return 0;
    TargetID = EffectState.ApplyEffectParameters.TargetStateObjectRef.ObjectID;
    if (TargetID <= 0 || EffectState.ApplyEffectParameters.SourceStateObjectRef.ObjectID != TargetID
        || X2Effect_DelayedDestruction(EffectState.GetX2Effect()) == none)
        return 0;
    return TargetID;
}

/** Collect unique object IDs from at most 256 current effect states.
 * The history iterator is not asked for removed or historical instances.
 */
static function CollectDestructionFuseIDs(XComGameStateHistory History, out array<int> FuseIDs)
{
    local XComGameState_Effect EffectState;
    local int Checked, TargetID;

    FuseIDs.Length = 0;
    if (History == none)
        return;
    foreach History.IterateByClassType(class'XComGameState_Effect', EffectState)
    {
        if (Checked >= 256)
            break;
        ++Checked;
        TargetID = ActiveDestructionFuseTarget(EffectState);
        if (TargetID > 0 && FuseIDs.Find(TargetID) == INDEX_NONE)
            FuseIDs.AddItem(TargetID);
    }
}

/** Resolve positive detonation evidence for a currently observable destructible.
 * Check the native visibility of its object or tile, since some scenery is not
 * a unit target. The caller supplies the current object and its verified fuse.
 */
static function XComDestructibleActor ReadReadyExplosiveActor(
    XComGameState_Destructible ObjectState, int PlayerID, bool bHasFuse)
{
    local XComDestructibleActor Destructible;
    local TTile ObjectTile;

    if (ObjectState == none || ObjectState.bRemoved || ObjectState.Health <= 0
        || ObjectState.ObjectID <= 0 || PlayerID <= 0)
        return none;
    Destructible = XComDestructibleActor(ObjectState.GetVisualizer());
    if (Destructible == none || Destructible.bDeleteMe || Destructible.ObjectID != ObjectState.ObjectID
        || !FutureBlastStillPossible(Destructible.Health,
            Destructible.IsInState('_Destroyed'), Destructible.IsInState('Dead'),
            Destructible.IsInState('_DestructionStarted')))
        return none;
    ObjectTile = ObjectState.TileLocation;
    if (!class'X2TacticalVisibilityHelpers'.static.CanSquadSeeTarget(PlayerID, ObjectState.ObjectID)
        && (`XWORLD == none || `XWORLD.IsTileOutOfRange(ObjectTile)
            || !class'X2TacticalVisibilityHelpers'.static.CanSquadSeeLocation(PlayerID, ObjectTile)))
        return none;
    // Pristine actors with alternate annihilation events use a different action list.
    if ((!Destructible.bDamaged && Destructible.AnnihilatedEvents.Length > 0)
        || Destructible.DestroyedEvents.Length > 64
        || (!bHasFuse && (Destructible.Toughness == none || !Destructible.IsReadyToExplode())))
        return none;
    return Destructible;
}

/** Append native inclusive XYZ boxes, as min/max tile pairs, for enabled
 * destruction actions that damage units. Charge the budget per inspected event.
 */
static function AppendReadyExplosionBounds(XComDestructibleActor Destructible,
    out array<TTile> Bounds, out int RemainingEvents)
{
    local XComDestructibleActor_Action_RadialDamage RadialEvent;
    local TTile MinTile, MaxTile;
    local int Index;

    if (Destructible == none)
        return;
    for (Index = 0; Index < Destructible.DestroyedEvents.Length && RemainingEvents > 0; ++Index)
    {
        --RemainingEvents;
        RadialEvent = XComDestructibleActor_Action_RadialDamage(Destructible.DestroyedEvents[Index].Action);
        if (RadialEvent == none || !RadialEvent.bEnabled || RadialEvent.UnitDamage <= 0.0)
            continue;
        RadialEvent.GetBlastExtents(MinTile, MaxTile);
        if (MinTile.X > MaxTile.X || MinTile.Y > MaxTile.Y || MinTile.Z > MaxTile.Z)
            continue;
        Bounds.AddItem(MinTile);
        Bounds.AddItem(MaxTile);
    }
}

/** Snapshot observed ready explosions for the current local XCOM planner.
 * Read at most 256 current destructible states and 64 destruction events.
 * The output contains positive evidence only and expires with this decision.
 */
static function CollectReadyExplosionBounds(XComGameState_Unit Observer, out array<TTile> Bounds)
{
    local XComGameStateHistory History;
    local XComGameState_Destructible ObjectState;
    local XComDestructibleActor Destructible;
    local array<int> FuseIDs;
    local int HistoryIndex, PlayerID, Checked, RemainingEvents;

    Bounds.Length = 0;
    History = `XCOMHISTORY;
    PlayerID = ReadyExplosionPlayerID(Observer, History);
    if (PlayerID <= 0)
        return;

    HistoryIndex = History.GetCurrentHistoryIndex();
    CollectDestructionFuseIDs(History, FuseIDs);
    RemainingEvents = 64;
    foreach History.IterateByClassType(class'XComGameState_Destructible', ObjectState)
    {
        if (Checked >= 256 || RemainingEvents == 0)
            break;
        ++Checked;
        if (ObjectState == none)
            continue;
        Destructible = ReadReadyExplosiveActor(ObjectState, PlayerID,
            FuseIDs.Find(ObjectState.ObjectID) != INDEX_NONE);
        if (Destructible != none)
            AppendReadyExplosionBounds(Destructible, Bounds, RemainingEvents);
    }
    if (History != `XCOMHISTORY || History.GetCurrentHistoryIndex() != HistoryIndex)
        Bounds.Length = 0;
}

/** Test the exact proposed landing tile against the observed native boxes. */
static function bool IsInReadyExplosionBounds(TTile Tile, const out array<TTile> Bounds)
{
    local TTile MinTile, MaxTile;
    local int Index;

    for (Index = 0; Index + 1 < Bounds.Length; Index += 2)
    {
        MinTile = Bounds[Index];
        MaxTile = Bounds[Index + 1];
        if (BlastExtentsContain(Tile.X, Tile.Y, Tile.Z,
            MinTile.X, MinTile.Y, MinTile.Z, MaxTile.X, MaxTile.Y, MaxTile.Z))
            return true;
    }
    return false;
}

static function int RemainingInspectionBudget(int RemainingChecks)
{
    return Max(0, RemainingChecks - 1);
}

// The controller owns one budget across all unit movement searches. Unknown
// endpoints do not receive a cheaper score than the largest known penalty.
static function float InspectRiskAtTile(XComGameState_Unit UnitState, TTile Tile,
    const out array<StateObjectReference> VisibleEnemies, out int RemainingCoverChecks)
{
    if (UnitState == none || `XWORLD == none || `XCOMHISTORY == none)
        return 0.0;
    if (VisibleEnemies.Length == 0 && !class'APX_FullIntel'.default.EnableFullIntel)
        return 0.0;
    if (RemainingCoverChecks <= 0)
        return 42.0;
    RemainingCoverChecks = RemainingInspectionBudget(RemainingCoverChecks);
    return RiskAtTile(UnitState, Tile, VisibleEnemies);
}

static function float ExplosiveCoverPenalty(float NativeUnitDamage,
    bool bPossibleCoverDetonation, float HealthFraction)
{
    if (!bPossibleCoverDetonation || NativeUnitDamage <= 0.0)
        return 0.0;
    return FMin(42.0, 12.0 + FMin(18.0, NativeUnitDamage * 2.0)
        + (1.0 - FClamp(HealthFraction, 0.0, 1.0)) * 12.0);
}

// Installed melee capability is enough to consider a future accidental
// cover detonation. This is a bounded reach estimate, not an assumption that
// an enemy will move, attack or have AP in the next turn.
static function bool MayDamageCoverFromPosition(bool bMeleeOnly,
    bool bHasRangedDamage, bool bHasAreaAbility, float MoveTiles,
    int DeltaX, int DeltaY, int DeltaZ)
{
    local float ApproximateMeleeReach;

    if (Abs(DeltaZ) > 2)
        return false;
    if (bMeleeOnly)
    {
        // One move plus a three-tile swing buffer covers stock ScythingClaws.
        // This capped square estimate is not an exact path/cone forecast.
        ApproximateMeleeReach = FClamp(MoveTiles + 3.0, 4.0, 16.0);
        return Abs(DeltaX) <= ApproximateMeleeReach
            && Abs(DeltaY) <= ApproximateMeleeReach;
    }
    return (bHasRangedDamage || bHasAreaAbility)
        && Abs(DeltaX) <= 22 && Abs(DeltaY) <= 22;
}

static function bool HasRelevantDestructionThreat(
    XComGameState_Unit UnitState, TTile Position,
    const out array<StateObjectReference> VisibleEnemies)
{
    local XComGameState_Unit Enemy;
    local StateObjectReference Ref;
    local int Checked;

    foreach VisibleEnemies(Ref)
    {
        if (++Checked > 32)
            return true; // Uninspected contacts may still threaten scenery.
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
        if (Enemy == none || !Enemy.IsAlive() || Enemy.IsIncapacitated()
            || Enemy.bRemovedFromPlay || !UnitState.IsEnemyUnit(Enemy))
            continue;
        // A nearby Faceless/other melee unit can damage destructible scenery
        // even without an equipped ranged weapon. Read installed capabilities
        // and public mobility, not enemy current AP/cooldowns or future intent.
        if (MayDamageCoverFromPosition(
            Enemy.IsMeleeOnly(),
            class'APX_EnemyKnowledge'.static.PrimaryWeaponMeanDamage(Enemy) > 0.0,
            (class'APX_EnemyKnowledge'.static.CapabilityFlags(Enemy) & 2) != 0,
            FMax(0.0, Enemy.GetCurrentStat(eStat_Mobility))
                * class'XComWorldData'.const.WORLD_METERS_TO_UNITS_MULTIPLIER
                / class'XComWorldData'.const.WORLD_StepSize,
            Enemy.TileLocation.X - Position.X,
            Enemy.TileLocation.Y - Position.Y,
            Enemy.TileLocation.Z - Position.Z))
            return true;
    }
    return false;
}

static function float RiskAtTile(XComGameState_Unit UnitState, TTile Tile,
    const out array<StateObjectReference> VisibleEnemies)
{
    local array<Actor> Actors;
    local array<StateObjectReference> ThreatRefs;
    local array<Actor> Seen;
    local XComDestructibleActor Destructible;
    local XComDestructibleActor_Action_RadialDamage RadialEvent;
    local Actor Candidate;
    local TTile ProbeTile, MinTile, MaxTile;
    local int Probe, Index, SampledActors, SampledEvents;
    local float Damage, HealthFraction, WorstRisk;

    if (UnitState == none || `XWORLD == none || `XCOMHISTORY == none)
        return 0.0;
    ThreatRefs = VisibleEnemies;
    if (class'APX_FullIntel'.default.EnableFullIntel)
        class'APX_FullIntel'.static.GetKnownEnemies(UnitState, ThreatRefs);
    if (!HasRelevantDestructionThreat(UnitState, Tile, ThreatRefs))
        return 0.0;

    HealthFraction = UnitState.GetCurrentStat(eStat_HP)
        / FMax(1.0, UnitState.GetMaxStat(eStat_HP));
    // Sample only the destination and its four cardinal neighbors, not every
    // object on the whole map. A car immediately beside cover is included.
    for (Probe = 0; Probe < 5; ++Probe)
    {
        ProbeTile = Tile;
        switch (Probe)
        {
        case 1: ++ProbeTile.X; break;
        case 2: --ProbeTile.X; break;
        case 3: ++ProbeTile.Y; break;
        case 4: --ProbeTile.Y; break;
        }
        if (`XWORLD.IsTileOutOfRange(ProbeTile))
            continue;
        Actors = `XWORLD.GetActorsOnTile(ProbeTile, true);
        foreach Actors(Candidate)
        {
            // Count actor entries, including duplicates, to bound iteration
            // as well as the expensive event inspections across all probes.
            if (SampledActors >= 16)
                return 42.0;
            ++SampledActors;
            if (Candidate == none || Seen.Find(Candidate) != INDEX_NONE)
                continue;
            Seen.AddItem(Candidate);
            Destructible = XComDestructibleActor(Candidate);
            if (Destructible == none)
                continue;
            if (!FutureBlastStillPossible(Destructible.Health,
                Destructible.IsInState('_Destroyed'), Destructible.IsInState('Dead'),
                Destructible.IsInState('_DestructionStarted')))
                continue;
            // GetRadialDamageTiles builds an unbounded UC tile array. Read
            // the same stock event extents directly without enumerating it.
            if (Destructible.DestroyedEvents.Length > 32 - SampledEvents)
                return 42.0;
            Damage = 0.0;
            for (Index = 0; Index < Destructible.DestroyedEvents.Length; ++Index)
            {
                if (SampledEvents >= 32)
                    return 42.0;
                ++SampledEvents;
                RadialEvent = XComDestructibleActor_Action_RadialDamage(
                    Destructible.DestroyedEvents[Index].Action);
                if (RadialEvent == none || RadialEvent.UnitDamage <= 0.0)
                    continue;
                RadialEvent.GetBlastExtents(MinTile, MaxTile);
                if (BlastExtentsContain(Tile.X, Tile.Y, Tile.Z,
                    MinTile.X, MinTile.Y, MinTile.Z, MaxTile.X, MaxTile.Y, MaxTile.Z))
                    Damage += RadialEvent.UnitDamage;
            }
            // Sum only nominal event damage whose extents contain this tile;
            // do not add different cars as though all must detonate together.
            WorstRisk = FMax(WorstRisk,
                ExplosiveCoverPenalty(Damage, true, HealthFraction));
        }
    }
    return WorstRisk;
}
