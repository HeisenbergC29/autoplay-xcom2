/** Forecast a native destructible and compare a verified immediate effect.
 * The recorder only reads Scan. The controller owns a separate decision-local
 * instance for tactical offers and must recheck the selected slot before use.
 */
class APX_EnvironmentTarget extends Object
    dependson(X2GameRuleset, X2TacticalGameRulesetDataStructures, XComDestructibleActor, XComWorldData);

/** One slot in one history view. Negative numbers denote unavailable measurements.
 * Report only a public object, never a hidden actor, archetype or unit list.
 */
struct EnvironmentForecast
{
    var int SourceID, AbilityID, Slot, ObjectID, HitChance;
    var int Health, TotalHealth, DamageMin, DamageMax, DamageThreshold, DelayTurns, EventTurns;
    var bool bEligible, bDamaged, bHasBounds;
    var string Timing, Branch;
    var float Radius, UnitDamage, Shred, EventTime;
    var TTile Origin, MinTile, MaxTile;
    var XComDestructibleActor Prop;
    var XComDestructibleActor_Action_RadialDamage Radial;
    var XComGameState_Ability Ability;
    var name DamageType;
    var int Spent, AmmoSpent, TargetCount;
    var float Value;
    var array<int> Occupants;
    var int SurvivorID;
};

var private XComGameStateHistory DecisionHistory;
var private XComGameState DecisionFrame;
var private int DecisionIndex, CheckedOffers;
var private APX_AreaAttackPlanner Protection;
var private array<EnvironmentForecast> Offers;
var private string LastReason;

/** Read the primary effect before NormalDamagePreview's UI-only replacement
 * with destroyed-object damage. An additional conditional hit, custom preview
 * or nonstandard targeting model cannot certify either endpoint of this range.
 */
private static function string ReadHit(XComGameState_Ability Ability, AvailableTarget Target,
    out EnvironmentForecast Info)
{
    local X2AbilityTemplate Template;
    local X2AbilityToHitCalc_StandardAim Aim;
    local X2Effect Effect;
    local X2Effect_ApplyWeaponDamage DirectDamage;
    local WeaponDamageValue Low, High;
    local ShotBreakdown Breakdown;
    local int AllowsShield;

    Template = Ability.GetMyTemplate();
    if (Template == none || Template.AbilityTargetStyle == none
        || !Template.AbilityTargetStyle.IsA('X2AbilityTarget_Single')
        || Template.AbilityTargetStyle.IsA('X2AbilityTarget_MovingMelee')
        || Template.AbilityMultiTargetStyle != none || Target.AdditionalTargets.Length != 0
        || Template.AbilityMultiTargetEffects.Length != 0 || Template.bUseThrownGrenadeEffects
        || Template.bUseLaunchedGrenadeEffects)
        return "unsupported_targeting";
    Aim = X2AbilityToHitCalc_StandardAim(Template.AbilityToHitCalc);
    if (Aim == none || Aim.bMeleeAttack || Aim.bReactionFire || Aim.bIndirectFire || Aim.bMultiTargetOnly
        || Template.DamagePreviewFn != none || Template.AbilityTargetEffects.Length > 32)
        return "unsupported_preview";
    foreach Template.AbilityTargetEffects(Effect)
    {
        if (Effect == none || !Effect.bApplyOnHit || !Effect.bAppliesDamage)
            continue;
        if (DirectDamage != none || Effect.TargetConditions.Length > 0
            || Effect.ApplyChanceFn != none || Effect.ApplyChance != 0
            || Effect.MinStatContestResult != 0 || Effect.MaxStatContestResult != 0)
            return "conditional_or_multiple";
        DirectDamage = X2Effect_ApplyWeaponDamage(Effect);
        if (DirectDamage == none)
            return "unsupported_effect";
    }
    if (DirectDamage == none)
        return "no_direct_preview";
    Info.HitChance = Clamp(Ability.GetShotBreakdown(Target, Breakdown), 0, 100);
    if (Info.HitChance == 0 || Breakdown.bIsMultiShot)
        return "unverified_hit";
    DirectDamage.GetDamagePreview(Target.PrimaryTarget, Ability, true, Low, High, AllowsShield);
    if (Low.Damage < 0 || High.Damage < Low.Damage || High.Damage <= 0)
        return "invalid_damage_range";
    Info.DamageMin = Low.Damage;
    Info.DamageMax = High.Damage;
    if (Breakdown.ResultTable[eHit_Graze] > 0 || Breakdown.ResultTable[eHit_Crit] > 0)
        return "additional_hit_outcomes";
    return "";
}

/** Read the single enabled unit-affecting radial event or a transition to delayed
 * destruction. Presentation time is not a turn count. Native extents are an
 * inclusive box only, never proof that every occupant will be affected.
 */
private static function string ReadEvents(const out array<DestructibleActorEvent> Events,
    bool bOnDamage, out EnvironmentForecast Info)
{
    local XComDestructibleActor_Action Effect;
    local XComDestructibleActor_Action_RadialDamage Radial;
    local XComDestructibleActor_Action_DamageOverTime Delay;
    local TTile MinTile, MaxTile;
    local int Index;
    local string Found;

    if (Events.Length > 64)
        return "event_limit";
    for (Index = 0; Index < Events.Length; ++Index)
    {
        Effect = Events[Index].Action;
        if (Effect == none || !Effect.bEnabled)
            continue;
        Radial = XComDestructibleActor_Action_RadialDamage(Effect);
        Delay = XComDestructibleActor_Action_DamageOverTime(Effect);
        if (Radial == none && Delay == none)
            continue;
        if (Found != "")
            return "multiple_events";
        Info.EventTurns = Events[Index].Turns;
        Info.EventTime = Events[Index].Time;
        if (Effect.bActivated || Info.EventTurns != 0)
            return "event_state_unknown";
        if (Delay != none)
        {
            if (!bOnDamage || Delay.NumTurns <= 0)
                return "invalid_delay";
            Info.DelayTurns = Delay.NumTurns;
            Found = "timer";
            continue;
        }
        Info.Radial = Radial;
        Info.DamageType = Radial.DamageTypeName;
        Info.Radius = Radial.DamageTileRadius;
        Info.UnitDamage = Radial.UnitDamage;
        Info.Shred = Radial.ArmorShred;
        if (Info.UnitDamage <= 0.0 || Info.Radius <= 0.0 || Radial.AffectFragileOnly)
            return "unverified_area";
        Radial.GetBlastExtents(MinTile, MaxTile);
        if (MinTile.X > MaxTile.X || MinTile.Y > MaxTile.Y || MinTile.Z > MaxTile.Z)
            return "invalid_extents";
        Info.MinTile = MinTile;
        Info.MaxTile = MaxTile;
        Info.bHasBounds = true;
        Found = "radial";
    }
    if (Found == "")
        return "no_radial";
    return Found;
}

/** Targetable actors use remaining state HP. Destruction skips the damaged
 * transition, and a pristine actor can substitute its annihilation event list.
 * A hit on an already damaged actor cannot start the same timed effect again.
 */
private static function string ForecastTransition(XComDestructibleActor Prop, out EnvironmentForecast Info)
{
    local string Evidence;

    if (Info.DamageMax >= Info.Health)
    {
        if (!Info.bDamaged && Prop.AnnihilatedEvents.Length > 0)
        {
            Info.Branch = "annihilated";
            Evidence = ReadEvents(Prop.AnnihilatedEvents, false, Info);
        }
        else
        {
            Info.Branch = "destroyed";
            Evidence = ReadEvents(Prop.DestroyedEvents, false, Info);
        }
        if (Info.DamageMin < Info.Health)
            return "partial_destruction";
    }
    else
    {
        if (Info.bDamaged || Info.DamageMax < Info.DamageThreshold)
        {
            Info.Timing = "none";
            if (Info.bDamaged)
                return "already_damaged";
            return "below_threshold";
        }
        Info.Branch = "damaged";
        Evidence = ReadEvents(Prop.DamagedEvents, true, Info);
        if (Evidence == "timer")
        {
            Info.Branch = "damaged_then_destroyed";
            Evidence = ReadEvents(Prop.DestroyedEvents, false, Info);
        }
        if (Info.DamageMin < Info.DamageThreshold)
            return "partial_damage";
    }
    if (Evidence == "no_radial")
    {
        Info.Timing = "none";
        return Evidence;
    }
    if (Evidence != "radial")
        return Evidence;
    if (Info.DelayTurns > 0)
    {
        Info.Timing = "delayed";
        return "damage_timer";
    }
    Info.DelayTurns = 0;
    Info.Timing = "immediate";
    return "on_transition";
}

/** Read only the original slot of a current action. A stale selection must
 * never be repaired by moving to another slot or a different ability.
 */
private static function string Inspect(XComGameState_Unit Soldier, const out AvailableAction Action,
    int AbilityID, int Slot, int ExpectedID, out EnvironmentForecast Info)
{
    local EnvironmentForecast Empty;
    local XComGameState_Ability Ability;
    local XComGameState_Destructible ObjectState;
    local XComDestructibleActor Prop;
    local string Issue;

    Info = Empty;
    Info.Slot = Slot;
    Info.AbilityID = AbilityID;
    Info.Timing = "uncertain";
    Info.Branch = "unknown";
    Info.HitChance = -1;
    Info.DamageMin = -1;
    Info.DamageMax = -1;
    Info.DelayTurns = -1;
    Info.EventTurns = -1;
    Info.EventTime = -1.0;
    if (class'APX_ExplosiveCoverKnowledge'.static.ReadyExplosionPlayerID(Soldier, `XCOMHISTORY) <= 0
        || !Soldier.IsAlive() || !Soldier.IsAbleToAct())
        return "invalid_owner";
    Info.SourceID = Soldier.ObjectID;
    if (AbilityID <= 0 || Action.AbilityObjectRef.ObjectID != AbilityID
        || Action.AvailableCode != 'AA_Success' || !Action.bInputTriggered || Action.bFreeAim)
        return "action_unavailable";
    if (ExpectedID <= 0 || Slot < 0 || Slot >= Action.AvailableTargets.Length)
        return "missing_slot";
    if (Action.AvailableTargets[Slot].PrimaryTarget.ObjectID != ExpectedID)
        return "changed_slot";
    Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(AbilityID));
    if (Ability == none || Ability.bRemoved || Ability.ObjectID != AbilityID
        || Ability.OwnerStateObject.ObjectID != Soldier.ObjectID)
        return "wrong_ability_owner";
    ObjectState = XComGameState_Destructible(`XCOMHISTORY.GetGameStateForObjectID(ExpectedID));
    if (ObjectState == none || ObjectState.bRemoved || ObjectState.ObjectID != ExpectedID)
        return "object_unavailable";
    if (!class'X2TacticalVisibilityHelpers'.static.CanXComSquadSeeTarget(ExpectedID))
        return "not_visible";
    Info.ObjectID = ExpectedID;
    if (ObjectState.Health == 0)
        return "destroyed";
    if (ObjectState.Health < 0 || !ObjectState.IsTargetable(Soldier.GetTeam())
        || !Soldier.TargetIsEnemy(ExpectedID) || `XWORLD.IsTileOutOfRange(ObjectState.TileLocation))
        return "not_targetable";
    if (class'Helpers'.static.IsObjectiveTarget(ExpectedID)
        || `XCOMHISTORY.GetGameStateComponentForObjectID(ExpectedID, class'XComGameState_ObjectiveInfo') != none)
        return "mission_objective";
    Prop = XComDestructibleActor(ObjectState.GetVisualizer());
    if (Prop == none || Prop.bDeleteMe || Prop.ObjectID != ExpectedID || Prop.Toughness == none
        || Prop.Toughness.bInvincible || !Prop.IsTargetable())
        return "invalid_actor";
    if (!class'APX_ExplosiveCoverKnowledge'.static.FutureBlastStillPossible(Prop.Health,
        Prop.IsInState('_Destroyed'), Prop.IsInState('Dead'), Prop.IsInState('_DestructionStarted')))
        return "destroyed";
    if (Prop.Health != ObjectState.Health || Prop.TotalHealth < Prop.Health
        || (Prop.bDamaged && !Prop.IsInState('_Damaged'))
        || (!Prop.bDamaged && !Prop.IsInState('_Pristine')))
        return "state_unsettled";
    Info.bEligible = true;
    Info.Prop = Prop;
    Info.Ability = Ability;
    Info.TargetCount = Action.AvailableTargets.Length;
    Info.Origin = ObjectState.TileLocation;
    Info.Health = ObjectState.Health;
    Info.TotalHealth = Prop.TotalHealth;
    Info.bDamaged = Prop.bDamaged;
    Info.DamageThreshold = Max(1, Info.Health - int(Prop.TotalHealth
        * class'XComDestructibleActor'.const.DestructibleActorDamagedThreshold));
    if (Prop.Toughness.bFragile)
        Info.DamageThreshold = 1;
    if (Prop.bUsingDefaultEffects)
        return "fallback_events";
    Issue = ReadHit(Ability, Action.AvailableTargets[Slot], Info);
    if (Issue != "")
        return Issue;
    return ForecastTransition(Prop, Info);
}

/** Only primitive, pre-submission fields survive the decision. Zero object ID
 * indicates a rejected slot for which no public identity was established.
 */
private static function string Describe(const out EnvironmentForecast Info, string Reason, int HistoryIndex)
{
    local string Fields;

    Fields = "|history=" $ HistoryIndex $ "|unit=" $ Info.SourceID $ "|ability_id=" $ Info.AbilityID
        $ "|target_index=" $ Info.Slot $ "|object_id=" $ Info.ObjectID $ "|eligible=" $ Info.bEligible
        $ "|timing=" $ Info.Timing $ "|reason=" $ Reason $ "|branch=" $ Info.Branch;
    if (!Info.bEligible)
        return Fields;
    Fields $= "|hp=" $ Info.Health $ "|total_hp=" $ Info.TotalHealth $ "|damaged=" $ Info.bDamaged
        $ "|damage_threshold=" $ Info.DamageThreshold $ "|hit_chance=" $ Info.HitChance
        $ "|damage_min=" $ Info.DamageMin $ "|damage_max=" $ Info.DamageMax
        $ "|delay_turns=" $ Info.DelayTurns $ "|event_turns=" $ Info.EventTurns $ "|event_time=" $ Info.EventTime
        $ "|x=" $ Info.Origin.X $ "|y=" $ Info.Origin.Y $ "|z=" $ Info.Origin.Z;
    if (Info.bHasBounds)
        Fields $= "|radius_tiles=" $ Info.Radius $ "|unit_damage=" $ Info.UnitDamage $ "|shred=" $ Info.Shred
            $ "|min_x=" $ Info.MinTile.X $ "|min_y=" $ Info.MinTile.Y $ "|min_z=" $ Info.MinTile.Z
            $ "|max_x=" $ Info.MaxTile.X $ "|max_y=" $ Info.MaxTile.Y $ "|max_z=" $ Info.MaxTile.Z;
    return Fields;
}

/** Inspect only the current native offer, including abilities outside the
 * combat planner's configured names. No sorting, targeting callback or order.
 */
static function Scan(XComGameState_Unit Soldier, int HistoryIndex, out array<string> Pending)
{
    local XComGameStateHistory History;
    local GameRulesCache_Unit Cache;
    local AvailableAction Action;
    local EnvironmentForecast Info;
    local int Slot, ExpectedID, Checked;
    local string Reason;

    History = `XCOMHISTORY;
    if (Pending.Length >= 16 || class'APX_ExplosiveCoverKnowledge'.static.ReadyExplosionPlayerID(Soldier, History) <= 0
        || History.GetCurrentHistoryIndex() != HistoryIndex
        || !`TACTICALRULES.GetGameRulesCache_Unit(Soldier.GetReference(), Cache)
        || Cache.UnitObjectRef.ObjectID != Soldier.ObjectID || Cache.LastUpdateHistoryIndex != HistoryIndex)
        return;
    foreach Cache.AvailableActions(Action)
    {
        if (!Action.bInputTriggered || Action.bFreeAim || Action.AvailableCode != 'AA_Success')
            continue;
        for (Slot = 0; Slot < Action.AvailableTargets.Length; ++Slot)
        {
            if (Pending.Length >= 16)
                return;
            if (Checked >= 256)
            {
                Pending.AddItem("|history=" $ HistoryIndex $ "|unit=" $ Soldier.ObjectID $ "|reason=slot_limit");
                return;
            }
            ++Checked;
            ExpectedID = Action.AvailableTargets[Slot].PrimaryTarget.ObjectID;
            if (ExpectedID <= 0 || XComGameState_Destructible(History.GetGameStateForObjectID(ExpectedID)) == none)
                continue;
            Reason = Inspect(Soldier, Action, Action.AbilityObjectRef.ObjectID, Slot, ExpectedID, Info);
            if (History != `XCOMHISTORY || History.GetCurrentHistoryIndex() != HistoryIndex)
            {
                Pending.Length = 0;
                return;
            }
            Pending.AddItem(Describe(Info, Reason, HistoryIndex));
        }
    }
}

/** Pin the decision frame independently of the recorder and grenade setting.
 * Only the area's read-only protection methods are used. No path is spawned.
 */
function BeginDecision(int HistoryIndex)
{
    DecisionIndex = HistoryIndex;
    DecisionHistory = `XCOMHISTORY;
    if (DecisionHistory == none || HistoryIndex < 0 || DecisionHistory.GetCurrentHistoryIndex() != HistoryIndex)
        return;
    DecisionFrame = DecisionHistory.GetGameStateFromHistory(HistoryIndex);
    Protection = new(self) class'APX_AreaAttackPlanner';
}

/** A reused index on a different history or a replaced frame is stale. */
private function bool IsCurrent()
{
    return DecisionHistory != none && DecisionFrame != none && Protection != none
        && DecisionHistory == `XCOMHISTORY && `XWORLD != none && `TACTICALRULES != none
        && DecisionHistory.GetCurrentHistoryIndex() == DecisionIndex
        && DecisionHistory.GetGameStateFromHistory(DecisionIndex) == DecisionFrame;
}

/** Only an enabled, understood event may change the tactical area.
 * Reject unmodelled links, including delayed destruction on a neighbouring prop.
 */
private static function bool HasOtherEffect(const out array<DestructibleActorEvent> Events,
    optional XComDestructibleActor_Action_RadialDamage Allowed)
{
    local XComDestructibleActor_Action Response;
    local int Index;

    if (Events.Length > 64)
        return true;
    for (Index = 0; Index < Events.Length; ++Index)
    {
        Response = Events[Index].Action;
        if (Response == none || !Response.bEnabled || Response == Allowed)
            continue;
        if (XComDestructibleActor_Action_RadialDamage(Response) != none
            || XComDestructibleActor_Action_DamageOverTime(Response) != none
            || XComDestructibleActor_Action_RemoteEvent(Response) != none)
            return true;
    }
    return false;
}


/** Reject hidden damage channels in any actor selected by directional world damage. */
private static function bool SafeProp(XComDestructibleActor Prop)
{
    return Prop != none && !Prop.bDeleteMe && !Prop.bUsingDefaultEffects
        && !Prop.bDestroysSurroundingArea && Prop.AffectedChildren.Length == 0
        && !Prop.HasRadialDamage() && !HasOtherEffect(Prop.DamagedEvents)
        && !HasOtherEffect(Prop.DestroyedEvents) && !HasOtherEffect(Prop.AnnihilatedEvents);
}

/** Match the direction and adjacent destructibles used by the stock effect.
 * A facing cover icon alone is insufficient to credit destructible cover.
 */
private function bool BreakableCover(XComGameState_Unit Soldier, XComGameState_Unit Enemy, vector Direction)
{
    local DestructibleTileData Data;
    local XComDestructibleActor Prop;
    local int Index;
    local bool bBreakable;

    if (!`XWORLD.GetAdjacentDestructibles(Enemy, Data, Direction, Soldier)
        || Data.DestructibleActors.Length == 0 || Data.DestructibleActors.Length > 32)
        return false;
    for (Index = 0; Index < Data.DestructibleActors.Length; ++Index)
    {
        Prop = XComDestructibleActor(Data.DestructibleActors[Index]);
        if (!SafeProp(Prop) || Prop.Toughness == none)
            return false;
        if (!Prop.Toughness.bInvincible)
            bBreakable = true;
    }
    return bBreakable;
}

/** Bound the native tile walk and exclude linked objects. The source itself
 * is expected on these tiles. Its selected event was already checked by Inspect.
 */
private static function bool ClearScenery(const out EnvironmentForecast Info)
{
    local TTile Tile;
    local int X, Y, Z, Checked;
    local array<Actor> Actors;
    local Actor TileActor;
    local XComDestructibleActor Other;

    if ((Info.Branch != "demolition" && (Info.Prop.AffectedChildren.Length > 0 || Info.Radial.TileEffect != none))
        || `XWORLD.IsTileOutOfRange(Info.MinTile) || `XWORLD.IsTileOutOfRange(Info.MaxTile)
        || Info.Origin.X < Info.MinTile.X || Info.Origin.X > Info.MaxTile.X
        || Info.Origin.Y < Info.MinTile.Y || Info.Origin.Y > Info.MaxTile.Y
        || Info.Origin.Z < Info.MinTile.Z || Info.Origin.Z > Info.MaxTile.Z
        || Info.MaxTile.X - Info.MinTile.X > 15 || Info.MaxTile.Y - Info.MinTile.Y > 15
        || Info.MaxTile.Z - Info.MinTile.Z > 15
        || (Info.MaxTile.X - Info.MinTile.X + 1) * (Info.MaxTile.Y - Info.MinTile.Y + 1)
            * (Info.MaxTile.Z - Info.MinTile.Z + 1) > 1024)
        return false;
    if ((Info.Branch == "destroyed" && HasOtherEffect(Info.Prop.DestroyedEvents, Info.Radial))
        || (Info.Branch == "annihilated" && HasOtherEffect(Info.Prop.AnnihilatedEvents, Info.Radial))
        || (Info.Branch == "damaged" && HasOtherEffect(Info.Prop.DamagedEvents, Info.Radial)))
        return false;
    for (X = Info.MinTile.X; X <= Info.MaxTile.X; ++X)
    {
        for (Y = Info.MinTile.Y; Y <= Info.MaxTile.Y; ++Y)
        {
            for (Z = Info.MinTile.Z; Z <= Info.MaxTile.Z; ++Z)
            {
                Tile.X = X;
                Tile.Y = Y;
                Tile.Z = Z;
                if (`XWORLD.IsTileOutOfRange(Tile))
                    return false;
                Actors = `XWORLD.GetActorsOnTile(Tile, true);
                foreach Actors(TileActor)
                {
                    ++Checked;
                    if (Checked > 2048 || TileActor == none)
                        return false;
                    Other = XComDestructibleActor(TileActor);
                    if (Other == none || Other == Info.Prop)
                        continue;
                    if (Info.Branch == "demolition" && !SafeProp(Other))
                        return false;
                    if (Other.bDeleteMe || Other.bUsingDefaultEffects || Other.AffectedChildren.Length > 0
                        || Other.HasRadialDamage() || HasOtherEffect(Other.DamagedEvents)
                        || HasOtherEffect(Other.DestroyedEvents) || HasOtherEffect(Other.AnnihilatedEvents))
                        return false;
                }
            }
        }
    }
    return true;
}

/** Use the enclosing horizontal circle for vetoes only. It also covers floors
 * directly above and below the box. Never infer a hit or disclose a hidden ID.
 */
private function string ProtectedReason(XComGameState_Unit Soldier, const out EnvironmentForecast Info)
{
    local XComGameState_Unit Other;
    local XComGameState_InteractiveObject Interactive;
    local XComGameState_ObjectiveInfo Objective;
    local XComGameState_BaseObject ObjectiveOwner;
    local XComGameState_LootDrop Drop;
    local vector Center, Corner, Delta;
    local float Radius;
    local int Checked;

    Center = (`XWORLD.GetPositionFromTileCoordinates(Info.MinTile)
        + `XWORLD.GetPositionFromTileCoordinates(Info.MaxTile)) * 0.5;
    Corner = `XWORLD.GetPositionFromTileCoordinates(Info.MaxTile) - Center;
    Corner.Z = 0.0;
    Delta = `XWORLD.GetPositionFromTileCoordinates(Info.Origin) - Center;
    Delta.Z = 0.0;
    Radius = FMax(VSize(Corner), VSize(Delta) + `TILESTOUNITS(Info.Radius))
        + `TILESTOUNITS(FMax(1.0, Protection.SafetyBufferTiles));
    foreach DecisionHistory.IterateByClassType(class'XComGameState_Unit', Other)
    {
        ++Checked;
        if (Checked > 256)
            return "safety_limit";
        if (!Other.bRemoved && !Other.bRemovedFromPlay && (Other != Soldier || Info.Branch != "shredder")
            && (Protection.IsProtectedUnit(Soldier, Other) || Other.HasLoot())
            && Protection.FootprintNearImpact(X2GameRulesetVisibilityInterface(Other), Center, Radius, Other))
            return "protected_or_loot";
    }
    foreach DecisionHistory.IterateByClassType(class'XComGameState_ObjectiveInfo', Objective)
    {
        ++Checked;
        if (Checked > 256)
            return "safety_limit";
        if (Objective.bRemoved)
            continue;
        ObjectiveOwner = DecisionHistory.GetGameStateForObjectID(Objective.OwningObjectId);
        if (ObjectiveOwner == none || (!ObjectiveOwner.bRemoved
            && Protection.FootprintNearImpact(X2GameRulesetVisibilityInterface(ObjectiveOwner),
                Center, Radius, ObjectiveOwner)))
            return "objective";
    }
    foreach DecisionHistory.IterateByClassType(class'XComGameState_InteractiveObject', Interactive)
    {
        ++Checked;
        if (Checked > 256)
            return "safety_limit";
        if (!Interactive.bRemoved && !Interactive.bRemovedFromPlay && !Interactive.bBroken
            && (Interactive.HasLoot() || (Interactive.IsEnabled && Interactive.GetRequiresObjectiveGlint()))
            && Protection.FootprintNearImpact(X2GameRulesetVisibilityInterface(Interactive),
                Center, Radius, Interactive))
            return "interactive";
    }
    foreach DecisionHistory.IterateByClassType(class'XComGameState_LootDrop', Drop)
    {
        ++Checked;
        if (Checked > 256)
            return "safety_limit";
        if (Drop.bRemoved || !Drop.HasLoot())
            continue;
        if (`XWORLD.IsTileOutOfRange(Drop.TileLocation))
            return "loot_unknown";
        Delta = `XWORLD.GetPositionFromTileCoordinates(Drop.TileLocation) - Center;
        Delta.Z = 0.0;
        if (VSizeSq(Delta) <= Square(Radius))
            return "loot";
    }
    return "";
}

/** Reject unverified props on damaged tiles, including effects not represented by radial damage. */
static function bool HeavyTileSafe(TTile Tile)
{
    local array<Actor> Actors;
    local Actor Entry;
    local XComDestructibleActor Prop;

    if (`XWORLD.IsTileOutOfRange(Tile))
        return false;
    Actors = `XWORLD.GetActorsOnTile(Tile, true);
    if (Actors.Length > 64)
        return false;
    foreach Actors(Entry)
    {
        Prop = XComDestructibleActor(Entry);
        if (Prop != none && !SafeProp(Prop))
            return false;
    }
    return true;
}

/** Enclose the entire damaged strip. The shooter must be outside the actual cone. */
function bool ProtectedConeClear(XComGameState_Unit Soldier, const out array<TTile> Tiles)
{
    local EnvironmentForecast Info;
    local TTile Tile;

    if (!IsCurrent() || Tiles.Length == 0 || Tiles.Length > 512 || Soldier.UnitSize != 1)
        return false;
    Info.MinTile = Tiles[0];
    Info.MaxTile = Tiles[0];
    Info.Origin = Tiles[0];
    Info.Branch = "shredder";
    foreach Tiles(Tile)
    {
        if (Tile == Soldier.TileLocation || !HeavyTileSafe(Tile))
            return false;
        Info.MinTile.X = Min(Info.MinTile.X, Tile.X);
        Info.MinTile.Y = Min(Info.MinTile.Y, Tile.Y);
        Info.MaxTile.X = Max(Info.MaxTile.X, Tile.X);
        Info.MaxTile.Y = Max(Info.MaxTile.Y, Tile.Y);
    }
    return ProtectedReason(Soldier, Info) == "" && IsCurrent();
}

/** Find a currently legal covered shot from the same side of the enemy.
 * Read only this player's cache. The follow-up will be planned again from its actual state.
 */
private function bool HasCoverShot(XComGameState_Unit Ally, XComGameState_Unit Enemy,
    vector Direction, vector TargetPoint)
{
    local GameRulesCache_Unit Cache;
    local AvailableAction Candidate;
    local AvailableTarget Target;
    local XComGameState_Ability Shot;
    local vector AllyPoint, Offset;
    local float Angle;

    AllyPoint = `XWORLD.GetPositionFromTileCoordinates(Ally.TileLocation);
    Offset = AllyPoint - TargetPoint;
    Offset.Z = 0.0;
    if ((Normal(Offset) dot Direction) < 0.9 || `XWORLD.GetCoverTypeForTarget(AllyPoint, TargetPoint, Angle) == CT_None
        || !`TACTICALRULES.GetGameRulesCache_Unit(Ally.GetReference(), Cache)
        || Cache.UnitObjectRef.ObjectID != Ally.ObjectID || Cache.LastUpdateHistoryIndex != DecisionIndex)
        return false;
    foreach Cache.AvailableActions(Candidate)
    {
        if (Candidate.AvailableCode != 'AA_Success' || !Candidate.bInputTriggered || Candidate.bFreeAim)
            continue;
        Shot = XComGameState_Ability(DecisionHistory.GetGameStateForObjectID(Candidate.AbilityObjectRef.ObjectID));
        if (Shot == none || Shot.bRemoved || Shot.OwnerStateObject.ObjectID != Ally.ObjectID
            || Shot.GetMyTemplate() == none || (Shot.GetMyTemplateName() != 'StandardShot'
            && Shot.GetMyTemplateName() != 'SniperStandardFire' && Shot.GetMyTemplateName() != 'PistolStandardShot'))
            continue;
        foreach Candidate.AvailableTargets(Target)
        {
            if (Target.PrimaryTarget.ObjectID == Enemy.ObjectID && Target.AdditionalTargets.Length == 0
                && Shot.CanActivateAbility(Ally) == 'AA_Success'
                && Shot.GetMyTemplate().CheckTargetConditions(Shot, Ally, Enemy) == 'AA_Success')
                return true;
        }
    }
    return false;
}

/** Count at most three distinct current allied opportunities on this angle. */
private function int CoverAllies(XComGameState_Unit Soldier, XComGameState_Unit Enemy,
    vector Direction, vector TargetPoint)
{
    local XComGameState_Unit Ally;
    local int Total;

    foreach DecisionHistory.IterateByClassType(class'XComGameState_Unit', Ally)
    {
        if (Ally == Soldier || Ally.bRemoved || Ally.bRemovedFromPlay || Ally.GetTeam() != eTeam_XCom
            || Ally.GetAssociatedPlayerID() != Soldier.GetAssociatedPlayerID()
            || Ally.ControllingPlayer.ObjectID != Soldier.ControllingPlayer.ObjectID
            || !Ally.IsAbleToAct() || Ally.GetMyTemplate().bIsCosmetic)
            continue;
        if (HasCoverShot(Ally, Enemy, Direction, TargetPoint))
            ++Total;
        if (Total == 3)
            break;
    }
    return Total;
}

/** Protect both affected levels and nearby footprints, then estimate the opening.
 * No speculative destruction, future hit, movement or target damage enters this check.
 */
function int DemolitionWindow(XComGameState_Unit Soldier, XComGameState_Unit Enemy)
{
    local EnvironmentForecast Info;
    local XComWorldData World;
    local TTile SourceTile;
    local vector FromPoint, TargetPoint, Direction;
    local float Angle;
    local int Count, Rebuilds;

    if (!IsCurrent())
        return 0;
    World = `XWORLD;
    Rebuilds = World.NumRebuilds;
    Soldier.GetKeystoneVisibilityLocation(SourceTile);
    Enemy.GetKeystoneVisibilityLocation(Info.Origin);
    if (World.IsTileOutOfRange(SourceTile) || World.IsTileOutOfRange(Info.Origin))
        return 0;
    FromPoint = World.GetPositionFromTileCoordinates(SourceTile);
    TargetPoint = World.GetPositionFromTileCoordinates(Info.Origin);
    Direction = FromPoint - TargetPoint;
    Direction.Z = 0.0;
    Direction = Normal(Direction);
    if (World.GetCoverTypeForTarget(FromPoint, TargetPoint, Angle) == CT_None
        || !BreakableCover(Soldier, Enemy, Direction))
        return 0;
    Info.Branch = "demolition";
    Info.MinTile = Info.Origin;
    Info.MaxTile = Info.Origin;
    Info.MinTile.X -= 1;
    Info.MinTile.Y -= 1;
    Info.MaxTile.X += 1;
    Info.MaxTile.Y += 1;
    Info.MaxTile.Z += 1;
    Info.Radius = 1.5;
    if (!ClearScenery(Info) || ProtectedReason(Soldier, Info) != "")
        return 0;
    Count = CoverAllies(Soldier, Enemy, Direction, TargetPoint);
    if (!IsCurrent() || World != `XWORLD || World.NumRebuilds != Rebuilds)
        return 0;
    return Count;
}

/** A pending destruction already owns the forecast. Never claim its entire
 * value again for accelerating the transition. A truncated scan is inconclusive.
 */
private function bool ExistingCountdown(const out EnvironmentForecast Info)
{
    local XComGameState_Effect EffectState;
    local int Checked;

    if (Info.Prop.IsReadyToExplode())
        return true;
    foreach DecisionHistory.IterateByClassType(class'XComGameState_Effect', EffectState)
    {
        ++Checked;
        if (Checked > 256 || class'APX_ExplosiveCoverKnowledge'.static.ActiveDestructionFuseTarget(EffectState)
            == Info.ObjectID)
            return true;
    }
    return false;
}

/** Price one use, not one use per occupant. Only stock typed AP and ammo
 * costs are understood. Reject charges or custom costs instead of treating them as free.
 */
private static function bool ReadCost(XComGameState_Unit Soldier, out EnvironmentForecast Info)
{
    local X2AbilityCost Cost;
    local X2AbilityCost_Ammo AmmoCost;
    local XComGameState_Item Weapon;
    local array<name> Remaining;

    if (!class'APX_ActionEconomy'.static.ProjectAfterAction(Info.Ability, Soldier, Remaining))
        return false;
    Info.Spent = Soldier.ActionPoints.Length - Remaining.Length;
    foreach Info.Ability.GetMyTemplate().AbilityCosts(Cost)
    {
        if (Cost == none)
            return false;
        if (Cost.Class == class'X2AbilityCost_ActionPoints')
            continue;
        AmmoCost = X2AbilityCost_Ammo(Cost);
        if (AmmoCost == none || Cost.Class != class'X2AbilityCost_Ammo' || AmmoCost.UseLoadedAmmo)
            return false;
        Weapon = Info.Ability.GetSourceWeapon();
        if (Weapon == none || AmmoCost.CanAfford(Info.Ability, Soldier) != 'AA_Success')
            return false;
        if (!Weapon.HasInfiniteAmmo())
            Info.AmmoSpent += AmmoCost.CalcAmmoCost(Info.Ability, Weapon,
                `XCOMHISTORY.GetGameStateForObjectID(Info.ObjectID));
    }
    return Info.Spent >= 0 && Info.AmmoSpent >= 0;
}

/** Query the action directly, never PreActivate, which appends to CachedUnits.
 * Score each distinct, currently visible enemy using the ordinary attack scale.
 * Armor applies before shred. A shield counts toward the elimination threshold.
 */
private function string PriceOccupants(XComGameState_Unit Soldier,
    const out array<StateObjectReference> VisibleEnemies, out EnvironmentForecast Info)
{
    local array<XComGameState_Unit> Units;
    local XComGameState_Unit Enemy;
    local float Damage, Health, Result;
    local int Damaged;

    Info.Radial.GetUnitsInBlastRadius(Units);
    if (Units.Length == 0 || Units.Length > 64)
        return "unverified_occupants";
    foreach Units(Enemy)
    {
        if (Enemy == none || Enemy.ObjectID <= 0 || Enemy.bRemoved || Enemy.bRemovedFromPlay
            || DecisionHistory.GetGameStateForObjectID(Enemy.ObjectID) != Enemy
            || Protection.IsProtectedUnit(Soldier, Enemy) || Enemy.HasLoot()
            || !class'APX_CombatPlanner'.static.IsVisibleHostile(Soldier, Enemy, VisibleEnemies))
            return "unsafe_occupant";
        if (Info.Occupants.Find(Enemy.ObjectID) != INDEX_NONE)
            continue;
        Info.Occupants.AddItem(Enemy.ObjectID);
        if (Enemy.IsImmuneToDamage(Info.DamageType))
            continue;
        Health = Enemy.GetCurrentStat(eStat_HP) + Enemy.GetCurrentStat(eStat_ShieldHP);
        Damage = class'APX_CombatPlanner'.static.PreviewDamageAfterArmor(
            int(Info.UnitDamage), Enemy.GetArmorMitigationForUnitFlag(), 0, 1);
        if (Damage <= 0.0 || Health <= 0.0)
            continue;
        ++Damaged;
        if (Damage < Health)
            Info.SurvivorID = Enemy.ObjectID;
        Result += class'APX_CombatPlanner'.static.ScoreDamage(Damage, Damage, Health, Info.HitChance,
            class'APX_EnemyKnowledge'.static.TargetThreat(Enemy),
            1.0 - Enemy.GetCurrentStat(eStat_HP) / FMax(1.0, Enemy.GetMaxStat(eStat_HP))) - 5.0;
    }
    if (Damaged == 0)
        return "no_damage";
    // One base action credit. Retain the direct planner's free-action preference.
    Info.Value = 5.0 + Result - 4.0 * Max(0, Info.Spent - 1) - 8.0 * Max(0, Info.AmmoSpent - 1);
    if (Info.Spent == 0)
        Info.Value += 12.0;
    return "";
}

/** The current occupant list cannot certify occupancy at a later turn.
 * Ambush staging and uncertain previews stay on the ordinary planning path.
 */
private function string Assess(XComGameState_Unit Soldier, const out AvailableAction Action,
    int Slot, int ExpectedID, const out array<StateObjectReference> VisibleEnemies,
    out EnvironmentForecast Info)
{
    local string Reason;

    if (!IsCurrent() || Soldier == none || Soldier.IsConcealed())
        return "unready";
    Reason = Inspect(Soldier, Action, Action.AbilityObjectRef.ObjectID, Slot, ExpectedID, Info);
    if (!Info.bEligible || Info.Timing != "immediate")
        return Reason;
    if (!Info.bHasBounds || Info.Radial == none || Info.DamageType == ''
        || Info.EventTime < 0.0 || Info.HitChance < class'APX_CombatPlanner'.default.MinimumHitChance
        || `SecondWaveEnabled('ExplosiveFalloff'))
        return "unverified_damage";
    if (ExistingCountdown(Info))
        return "pending_or_unknown_timer";
    if (!ReadCost(Soldier, Info))
        return "unsupported_cost";
    if (!ClearScenery(Info))
        return "uncertain_chain";
    Reason = ProtectedReason(Soldier, Info);
    if (Reason != "")
        return Reason;
    Reason = PriceOccupants(Soldier, VisibleEnemies, Info);
    if (!IsCurrent())
        return "changed_history";
    return Reason;
}

/** Called only for a native non-unit slot declined by the objective scorer.
 * A small decision-wide budget is independent of every recording limit.
 */
function float Evaluate(XComGameState_Unit Soldier, const out AvailableAction Action,
    int Slot, const out array<StateObjectReference> VisibleEnemies)
{
    local EnvironmentForecast Info;
    local int ExpectedID;
    local APX_Controller Driver;

    if (Slot < 0 || Slot >= Action.AvailableTargets.Length || !IsCurrent())
        return -10000.0;
    ExpectedID = Action.AvailableTargets[Slot].PrimaryTarget.ObjectID;
    if (ExpectedID <= 0 || XComGameState_Destructible(DecisionHistory.GetGameStateForObjectID(ExpectedID)) == none
        || class'Helpers'.static.IsObjectiveTarget(ExpectedID))
        return -10000.0;
    if (CheckedOffers >= 16)
    {
        LastReason = "offer_limit";
        return -10000.0;
    }
    ++CheckedOffers;
    Driver = APX_Controller(Outer);
    if (Driver == none || !Driver.CanUseAction(Soldier, Action, Slot))
    {
        LastReason = "submission_gate";
        return -10000.0;
    }
    LastReason = Assess(Soldier, Action, Slot, ExpectedID, VisibleEnemies, Info);
    if (LastReason != "")
        return -10000.0;
    Offers.AddItem(Info);
    return Info.Value;
}

/** Return a nonlethal occupant only for the same vetted, single-victim
 * immediate explosion. Ambiguous offers cannot justify delaying the shot.
 */
function int SurvivingOccupant(int UnitID, int AbilityID, int Slot)
{
    local EnvironmentForecast Info;
    local int FoundID;

    if (!IsCurrent() || UnitID <= 0 || AbilityID <= 0 || Slot < 0)
        return 0;
    foreach Offers(Info)
    {
        if (Info.SourceID != UnitID || Info.AbilityID != AbilityID || Info.Slot != Slot)
            continue;
        if (!Info.bEligible || Info.Spent != 2 || Info.Occupants.Length != 1 || Info.SurvivorID <= 0
            || Info.Occupants[0] != Info.SurvivorID || FoundID != 0)
            return 0;
        FoundID = Info.SurvivorID;
    }
    return FoundID;
}

/** Preserve identity, transition, cost, footprint and actual occupants.
 * No comparison is allowed to repair a stale offer by searching for another slot.
 */
private static function bool SameOffer(const out EnvironmentForecast Before,
    const out EnvironmentForecast After)
{
    local int Occupant;

    if (Before.Prop != After.Prop || Before.Ability != After.Ability || Before.Radial != After.Radial
        || Before.ObjectID != After.ObjectID || Before.TargetCount != After.TargetCount
        || Before.Health != After.Health || Before.TotalHealth != After.TotalHealth
        || Before.bDamaged != After.bDamaged || Before.Branch != After.Branch
        || Before.EventTime != After.EventTime || Before.DamageThreshold != After.DamageThreshold
        || Before.DamageMin != After.DamageMin || Before.DamageMax != After.DamageMax
        || Before.HitChance != After.HitChance || Before.Origin != After.Origin
        || Before.MinTile != After.MinTile || Before.MaxTile != After.MaxTile
        || Before.Radius != After.Radius || Before.Shred != After.Shred
        || Before.DamageType != After.DamageType || Before.UnitDamage != After.UnitDamage
        || Before.Spent != After.Spent || Before.AmmoSpent != After.AmmoSpent
        || Before.Value != After.Value || Before.Occupants.Length != After.Occupants.Length)
        return false;
    foreach Before.Occupants(Occupant)
    {
        if (After.Occupants.Find(Occupant) == INDEX_NONE)
            return false;
    }
    return true;
}

/** Re-read the same legal order and all safety checks immediately before use.
 * Only a fully matching, fresh native entry may replace the cached order.
 */
private function string Refresh(XComGameState_Unit Soldier, const out EnvironmentForecast Before,
    out AvailableAction Order)
{
    local GameRulesCache_Unit Cache;
    local AvailableAction Candidate, Fresh;
    local EnvironmentForecast After;
    local array<StateObjectReference> VisibleEnemies;
    local string Reason;
    local int Matches;

    if (!IsCurrent() || !`TACTICALRULES.GetGameRulesCache_Unit(Soldier.GetReference(), Cache)
        || Cache.UnitObjectRef.ObjectID != Before.SourceID || Cache.LastUpdateHistoryIndex != DecisionIndex)
        return "stale_cache";
    foreach Cache.AvailableActions(Candidate)
    {
        if (Candidate.AbilityObjectRef.ObjectID == Before.AbilityID)
        {
            ++Matches;
            Fresh = Candidate;
        }
    }
    if (Matches != 1)
        return "changed_action";
    class'X2TacticalVisibilityHelpers'.static.GetAllVisibleEnemiesForPlayer(
        Soldier.ControllingPlayer.ObjectID, VisibleEnemies);
    Reason = Assess(Soldier, Fresh, Before.Slot, Before.ObjectID, VisibleEnemies, After);
    if (Reason != "")
        return Reason;
    if (!SameOffer(Before, After))
        return "changed_offer";
    Order = Fresh;
    return "";
}

/** Unrelated orders pass through unchanged. A rejected winner must be replanned. */
function bool Approve(XComGameState_Unit Soldier, out AvailableAction Order, int Slot)
{
    local EnvironmentForecast Before;

    foreach Offers(Before)
    {
        if (Before.SourceID != Soldier.ObjectID || Before.AbilityID != Order.AbilityObjectRef.ObjectID
            || Before.Slot != Slot)
            continue;
        if (Slot >= Order.AvailableTargets.Length || Order.AvailableTargets[Slot].PrimaryTarget.ObjectID != Before.ObjectID)
        {
            LastReason = "changed_order";
            return false;
        }
        LastReason = Refresh(Soldier, Before, Order);
        if (LastReason != "")
            return false;
        LastReason = "selected";
        return true;
    }
    if (Offers.Length > 0)
        LastReason = "other_action";
    return true;
}

/** A reason is public only at decision level. Hidden blockers have no identity. */
function string ChoiceReason()
{
    return LastReason;
}
