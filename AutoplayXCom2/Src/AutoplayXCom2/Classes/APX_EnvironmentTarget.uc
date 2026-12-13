/** Read-only evidence for a destructible in one native player action.
 * A forecast describes a regular hit. It never nominates, scores or submits a target.
 */
class APX_EnvironmentTarget extends Object
    dependson(X2GameRuleset, X2TacticalGameRulesetDataStructures, XComDestructibleActor);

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
};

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
