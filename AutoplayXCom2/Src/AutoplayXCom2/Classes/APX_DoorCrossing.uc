/** Open an ordinary closed door on the first step of a selected route, then let the game update sight. */
class APX_DoorCrossing extends Object
    dependson(X2GameRuleset, X2TacticalGameRulesetDataStructures, XGTacticalGameCoreNativeBase,
        XComInteractiveLevelActor, X2Condition_UnitInteractions);

/** A normal interaction requires one usable point, although the stock action does not spend it. */
static function bool NormalInput(XComGameState_Unit Soldier, XComGameState_Ability Ability, const out AvailableAction Order)
{
    local X2AbilityTemplate Template;
    local X2AbilityCost_ActionPoints Cost;
    local X2AbilityTarget_Single Single;
    local X2Condition_Interactive Condition;

    Template = Ability.GetMyTemplate();
    if (Ability.GetMyTemplateName() != 'Interact_OpenDoor' || Order.bFreeAim
        || Order.AvailableTargets.Length == 0 || Order.AvailableTargets.Length > 12
        || Template.Hostility != eHostility_Neutral || Template.bIsPassive
        || Template.AbilityCosts.Length != 1 || Template.AbilityTargetConditions.Length != 1
        || Template.AbilityMultiTargetStyle != none || Template.AbilityTargetEffects.Length != 0
        || Template.AbilityMultiTargetEffects.Length != 0 || Template.AbilityShooterEffects.Length != 0)
        return false;
    Single = X2AbilityTarget_Single(Template.AbilityTargetStyle);
    Cost = X2AbilityCost_ActionPoints(Template.AbilityCosts[0]);
    Condition = X2Condition_Interactive(Template.AbilityTargetConditions[0]);
    return Single != none && Single.bAllowInteractiveObjects && Cost != none && Cost.bFreeCost
        && Cost.GetPointCost(Ability, Soldier) == 1 && Condition != none
        && Condition.InteractionType == eInteractionType_Normal && Condition.RequiredAbilityName == 'Interact_OpenDoor';
}

/** The stock event broadcasts every interaction to the map. Decline maps with unmodelled scripted handling. */
static function bool NoScriptedInteraction()
{
    local WorldInfo World;
    local Sequence GameSequence;
    local array<SequenceObject> Events;

    World = class'WorldInfo'.static.GetWorldInfo();
    if (World == none)
        return false;
    GameSequence = World.GetGameSequence();
    if (GameSequence == none)
        return true;
    GameSequence.FindSeqObjectsByClass(class'SeqEvent_OnInteractiveObjectInteracted', true, Events);
    return Events.Length == 0;
}

/** Bound both directions of possible new sight, without trusting a trace through a still closed door. */
static function bool QuietCrossing(XComGameState_Unit Soldier, TTile NextTile)
{
    local XComGameState_Unit Other;
    local vector Center;
    local float Sight, Range;
    local int Checked;

    if (!class'APX_FullIntel'.default.EnableFullIntel || `XWORLD == none || !NoScriptedInteraction())
        return false;
    Center = `XWORLD.GetPositionFromTileCoordinates(NextTile);
    Sight = Soldier.GetVisibilityRadius();
    if (Sight <= 0.0)
        return false;
    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Other)
    {
        ++Checked;
        if (Checked > 256)
            return false;
        if (Other == Soldier || Other.bRemoved || Other.bRemovedFromPlay || !Other.IsAlive()
            || !Soldier.IsEnemyUnit(Other))
            continue;
        if (Other.GetMyTemplate() == none || `XWORLD.IsTileOutOfRange(Other.TileLocation)
            || Other.GetVisibilityRadius() <= 0.0 || Other.UnitSize < 1)
            return false;
        Range = `METERSTOUNITS(FMax(Sight, Other.GetVisibilityRadius())) + `TILESTOUNITS(2 + Other.UnitSize);
        if (VSizeSq(Center - `XWORLD.GetPositionFromTileCoordinates(Other.TileLocation)) <= Square(Range))
            return false;
    }
    return true;
}

/** Match a paired door socket to the actual edge being crossed. A nearby button or parallel door cannot qualify. */
static function bool MatchesEdge(XComInteractiveLevelActor Visual, name SocketName, TTile NextTile)
{
    local SocketInteraction Link;
    local vector ExitLocation;
    local rotator ExitRotation;
    local int Matches;

    if (SocketName == '' || Visual.InteractionPoints.Length > 32)
        return false;
    foreach Visual.InteractionPoints(Link)
    {
        if (GetEnum(enum'EInteractionSocket', Link.SrcSocket) != SocketName)
            continue;
        if (Link.DestSocket == XGSOCKET_None || Link.SrcSocket == Link.DestSocket
            || !Visual.GetSocketTransform(GetEnum(enum'EInteractionSocket', Link.DestSocket), ExitLocation, ExitRotation)
            || `XWORLD.GetTileCoordinatesFromPosition(ExitLocation) != NextTile)
            return false;
        ++Matches;
    }
    return Matches == 1;
}

/** Require a unique live interaction point. The native builder otherwise falls back to index zero. */
static function bool DoorPoint(XComGameState_Unit Soldier, XComInteractiveLevelActor Visual, TTile NextTile)
{
    local array<XComInteractPoint> Points;
    local XComInteractPoint Point;
    local int Matches;

    Points = class'X2Condition_UnitInteractions'.static.GetUnitInteractionPoints(Soldier, eInteractionType_Normal);
    if (Points.Length == 0 || Points.Length > 32)
        return false;
    foreach Points(Point)
    {
        if (Point.InteractiveActor == none)
            return false;
        if (Point.InteractiveActor.ObjectID != Visual.ObjectID)
            continue;
        if (Point.InteractiveActor != Visual || `XWORLD.GetTileCoordinatesFromPosition(Point.Location) != Soldier.TileLocation
            || !MatchesEdge(Visual, Point.InteractSocketName, NextTile))
            return false;
        ++Matches;
    }
    return Matches == 1;
}

/** Exclude toggles that would close, require a key, change mission state, break the object or acquire loot. */
static function bool PlainDoor(XComGameState_Unit Soldier, XComGameState_Ability Ability, int ObjectID,
    TTile NextTile, int HistoryIndex)
{
    local XComGameState_InteractiveObject Door;
    local XComInteractiveLevelActor Visual;
    local XGUnit ActorUnit;

    Door = XComGameState_InteractiveObject(`XCOMHISTORY.GetGameStateForObjectID(ObjectID));
    ActorUnit = XGUnit(Soldier.GetVisualizer());
    if (Door == none || Door.bRemoved || Door.bRemovedFromPlay || Door.bBroken || !Door.IsEnabled
        || !Door.IsDoor() || Door.HasLoot() || Door.GetRequiresObjectiveGlint() || Door.DetectionRange > 0.0
        || Door.bOffersTacticalHackRewards || Door.bOffersStrategyHackRewards || Door.MustBeHacked()
        || class'Helpers'.static.IsObjectiveTarget(ObjectID) || ActorUnit == none || !ActorUnit.m_bCanOpenWindowsAndDoors)
        return false;
    Visual = XComInteractiveLevelActor(Door.GetVisualizer());
    return Visual != none && Visual.ObjectID == ObjectID && Visual.IsDoor() && !Visual.IsOpenDoor(HistoryIndex)
        && !Visual.bDeleteMe && !Visual.bMustDestroy && !Visual.bTouchActivated && Visual.CachedLockInfo == none
        && Visual.InteractionAbilityTemplateName == 'Interact_OpenDoor' && Visual.GetInteractiveState() == Door
        && Door.CanInteractNormally(Soldier) && DoorPoint(Soldier, Visual, NextTile)
        && Ability.GetMyTemplate().CheckTargetConditions(Ability, Soldier, Door) == 'AA_Success';
}

/** Return a single legal target slot or none. Never activate the projected movement in this decision. */
static function int FindSlot(XComGameState_Unit Soldier, const out array<TTile> Path, int HistoryIndex,
    out AvailableAction Order, optional APX_MissionRecorder Recorder, optional float RouteValue)
{
    local XComGameState_Ability Ability;
    local GameRulesCache_Unit Cache;
    local int Index, Found, Count;
    local bool bReady;

    if (Soldier.UnitSize != 1 || Path.Length < 2 || Path[0] != Soldier.TileLocation || Path[0] == Path[1]
        || Soldier.NumActionPointsForMoving() <= 0 || !class'APX_MissionPlanner'.static.HasLegalMove(Soldier)
        || class'APX_MissionPlanner'.static.ShouldEvacuate(Soldier))
        return INDEX_NONE;
    Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Soldier.FindAbility('Interact_OpenDoor').ObjectID));
    if (Ability == none || !class'APX_RepositionPlanner'.static.MobilityOffer(Soldier, Ability, HistoryIndex, Cache, Order)
        || !NormalInput(Soldier, Ability, Order))
        return INDEX_NONE;
    bReady = QuietCrossing(Soldier, Path[1]);
    for (Index = 0; Index < Order.AvailableTargets.Length; ++Index)
    {
        if (bReady && Order.AvailableTargets[Index].AdditionalTargets.Length == 0
            && PlainDoor(Soldier, Ability, Order.AvailableTargets[Index].PrimaryTarget.ObjectID, Path[1], HistoryIndex))
        {
            Found = Index;
            ++Count;
        }
        else if (Recorder != none)
            Recorder.RecordCombatCheck(Soldier, Ability, HistoryIndex, Index, "door_crossing");
    }
    if (Count != 1 || !class'APX_NativeSkill'.static.CurrentActor(Soldier, Ability, HistoryIndex))
        return INDEX_NONE;
    if (Recorder != none)
        Recorder.RecordCombatCheck(Soldier, Ability, HistoryIndex, Found, "door_crossing", RouteValue);
    return Found;
}

/** Preserve both the target index and the exact door after diagnostics and native cache refresh. */
static function bool Refresh(XComGameState_Unit Soldier, const out array<TTile> Path, int HistoryIndex,
    const out AvailableAction Order, int Slot)
{
    local AvailableAction Fresh;

    return Slot >= 0 && Slot < Order.AvailableTargets.Length && FindSlot(Soldier, Path, HistoryIndex, Fresh) == Slot
        && Fresh.AbilityObjectRef.ObjectID == Order.AbilityObjectRef.ObjectID
        && Fresh.AvailableTargets[Slot].PrimaryTarget.ObjectID == Order.AvailableTargets[Slot].PrimaryTarget.ObjectID;
}
