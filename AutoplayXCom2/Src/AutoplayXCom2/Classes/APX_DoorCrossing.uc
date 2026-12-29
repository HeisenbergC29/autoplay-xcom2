/** Plan a single native door interaction, then let the game update sight and paths. */
class APX_DoorCrossing extends Object
    dependson(X2GameRuleset, X2TacticalGameRulesetDataStructures, XGTacticalGameCoreNativeBase,
        XComInteractiveLevelActor, X2Condition_UnitInteractions, X2GameRulesetVisibilityDataStructures);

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

/** 0 clear, 1 kick, 2 other destructive traversal, -1 no reliable path.
 * Challenge exempts destruction from the normal concealment rule but opening
 * a sight line may still reveal the mover. Keep the two facts separate.
 */
static function int CrossingRisk(XComGameState_Unit Soldier, const out array<TTile> Path)
{
    local array<PathPoint> Points;
    local PathPoint Point;
    local int Risk;

    if (Soldier == none || Path.Length < 2 || Path.Length > 128 || Path[0] != Soldier.TileLocation)
        return -1;
    class'X2PathSolver'.static.GetPathPointsFromPath(Soldier, Path, Points);
    if (Points.Length < 2 || Points.Length > 256)
        return -1;
    foreach Points(Point)
    {
        if (Point.Traversal == eTraversal_BreakWindow || Point.Traversal == eTraversal_BreakWall
            || Point.Traversal == eTraversal_Phasing || Point.Phasing)
            return 2;
        if (Point.Traversal == eTraversal_KickDoor)
            Risk = 1;
    }
    return Risk;
}

/** Check the whole player's side against a nearby detector when opening
 * from concealment. Do not rely on a sight ray blocked by the closed door.
 */
private static function bool HiddenFromObserver(XComGameState_Unit Soldier, XComGameState_Unit Enemy)
{
    local XComGameState_Unit Member;
    local vector Origin;
    local float Radius;
    local int Count;

    Origin = `XWORLD.GetPositionFromTileCoordinates(Enemy.TileLocation);
    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Member)
    {
        if (Member.GetAssociatedPlayerID() != Soldier.GetAssociatedPlayerID()
            || !Member.IsAlive() || Member.bRemovedFromPlay || Member.bRemoved)
            continue;
        ++Count;
        if (Count > 32 || Member.UnitSize != 1 || `XWORLD.IsTileOutOfRange(Member.TileLocation))
            return false;
        Radius = `METERSTOUNITS(Enemy.GetVisibilityRadius());
        if (Member.IsConcealed())
        {
            if (!Member.UnitBreaksConcealment(Enemy))
                continue;
            if (!Enemy.DoesUnitBreaksConcealmentIgnoringDistance())
                Radius = FMin(Radius, Member.GetConcealmentDetectionDistance(Enemy));
        }
        if (Radius < 0.0 || VSizeSq(Origin - `XWORLD.GetPositionFromTileCoordinates(Member.TileLocation))
            <= Square(Radius + `TILESTOUNITS(1 + Enemy.UnitSize)))
            return false;
    }
    return Count > 0;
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
            || (!Soldier.IsEnemyUnit(Other) && !(Soldier.IsConcealed() && Other.IsCivilian())))
            continue;
        if (Other.GetMyTemplate() == none || `XWORLD.IsTileOutOfRange(Other.TileLocation)
            || Other.GetVisibilityRadius() <= 0.0 || Other.UnitSize < 1)
            return false;
        Range = `METERSTOUNITS(FMax(Sight, Other.GetVisibilityRadius())) + `TILESTOUNITS(2 + Other.UnitSize);
        if (VSizeSq(Center - `XWORLD.GetPositionFromTileCoordinates(Other.TileLocation)) <= Square(Range)
            && (!Soldier.IsConcealed() || !HiddenFromObserver(Soldier, Other)))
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

/** Verify the intended toggle direction. Exclude locks, mission objects, damage and loot. */
static function bool PlainDoor(XComGameState_Unit Soldier, XComGameState_Ability Ability, int ObjectID,
    TTile NextTile, int HistoryIndex, optional bool bClosing)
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
    return Visual != none && Visual.ObjectID == ObjectID && Visual.IsDoor() && Visual.IsOpenDoor(HistoryIndex) == bClosing
        && !Visual.bDeleteMe && !Visual.bMustDestroy && !Visual.bTouchActivated && Visual.CachedLockInfo == none
        && Visual.InteractionAbilityTemplateName == 'Interact_OpenDoor' && Visual.GetInteractiveState() == Door
        && Door.CanInteractNormally(Soldier) && DoorPoint(Soldier, Visual, NextTile)
        && (!Soldier.IsConcealed() || !Ability.MayBreakConcealmentOnActivation(ObjectID))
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

/** Signed distance in tile steps along the doorway normal. Only an
 * adjacent cardinal socket pair may supply the normal.
 */
static function int DoorSide(TTile Inside, TTile Outside, TTile Tile)
{
    return (Outside.X - Inside.X) * (Tile.X - Inside.X)
        + (Outside.Y - Inside.Y) * (Tile.Y - Inside.Y);
}

/** A same-floor line through the middle of the opening is a possible
 * screening benefit. Do not promise that closing the door blocks peeks.
 */
static function bool ThroughOpening(TTile Inside, TTile Outside, TTile Observer)
{
    local int Depth, Lateral;

    if (Inside.Z != Outside.Z || Inside.Z != Observer.Z
        || Abs(Outside.X - Inside.X) + Abs(Outside.Y - Inside.Y) != 1)
        return false;
    Depth = DoorSide(Inside, Outside, Observer);
    Lateral = (Outside.X - Inside.X) * (Observer.Y - Inside.Y)
        - (Outside.Y - Inside.Y) * (Observer.X - Inside.X);
    return Depth > 0 && Abs(Lateral) < Depth;
}

/** Require a verified secondary observer through the opening, with all
 * local soldiers and the intended target remaining on the shooter's side.
 */
private static function bool ScreensOtherGroup(XComGameState_Unit Soldier, XComGameState_Unit Target,
    TTile Outside, int HistoryIndex)
{
    local XComGameState_AIGroup Primary, Group;
    local XComGameState_Unit Other;
    local GameRulesCache_VisibilityInfo Info;
    local bool bBenefit;
    local int Checked;

    if (DoorSide(Soldier.TileLocation, Outside, Target.TileLocation) > 0
        || `TACTICALRULES.VisibilityMgr == none)
        return false;
    Primary = class'APX_ContactEnvelope'.static.VerifiedMeleeContactGroup(Target, HistoryIndex);
    if (Primary == none)
        return false;
    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Other)
    {
        ++Checked;
        if (Checked > 256)
            return false;
        if (Other == Soldier || Other.bRemoved || Other.bRemovedFromPlay || !Other.IsAlive())
            continue;
        if (Other.GetAssociatedPlayerID() == Soldier.GetAssociatedPlayerID()
            && DoorSide(Soldier.TileLocation, Outside, Other.TileLocation) > 0)
            return false;
        if (Other.IsCivilian() || Other.IsIncapacitated() || Other.UnitSize != 1
            || !Soldier.IsEnemyUnit(Other) || Other.GroupMembershipID == Primary.ObjectID
            || !ThroughOpening(Soldier.TileLocation, Outside, Other.TileLocation))
            continue;
        Group = class'APX_ContactEnvelope'.static.VerifiedMeleeContactGroup(Other, HistoryIndex);
        if (Group != none && !Group.IsEngaged()
            && `TACTICALRULES.VisibilityMgr.GetVisibilityInfo(Other.ObjectID, Soldier.ObjectID, Info, HistoryIndex)
            && Info.bVisibleBasic && Info.bVisibleDefaultToDefault)
            bBenefit = true;
    }
    return bBenefit;
}

/** Test the four possible edges against the interaction's actual socket.
 * Parallel doors, more distant sockets and ambiguous points cannot qualify.
 */
private static function bool CoverDoor(XComGameState_Unit Soldier, XComGameState_Ability Ability,
    int DoorID, int HistoryIndex, XComGameState_Unit Target)
{
    local TTile Outside;
    local int Side;

    for (Side = 0; Side < 4; ++Side)
    {
        Outside = Soldier.TileLocation;
        if (Side == 0)
            Outside.X += 1;
        else if (Side == 1)
            Outside.X -= 1;
        else if (Side == 2)
            Outside.Y += 1;
        else
            Outside.Y -= 1;
        if (!`XWORLD.IsTileOutOfRange(Outside) && PlainDoor(Soldier, Ability, DoorID, Outside, HistoryIndex, true))
            return ScreensOtherGroup(Soldier, Target, Outside, HistoryIndex);
    }
    return false;
}

/** Match a single legal free toggle to close before a concealed opening.
 * No assumed movement or simulated door state is passed to the game.
 */
static function int FindCoverSlot(XComGameState_Unit Soldier, int TargetID, int HistoryIndex,
    out AvailableAction Order)
{
    local XComGameState_Ability Ability;
    local XComGameState_Unit Target;
    local GameRulesCache_Unit Cache;
    local int Index, Count, Found;

    if (!class'APX_FullIntel'.default.EnableFullIntel || !Soldier.IsConcealed()
        || Soldier.UnitSize != 1 || TargetID <= 0 || !NoScriptedInteraction())
        return INDEX_NONE;
    Target = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(TargetID));
    Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Soldier.FindAbility('Interact_OpenDoor').ObjectID));
    if (Target == none || !Soldier.IsEnemyUnit(Target) || !Target.IsAlive() || Target.bRemovedFromPlay
        || Ability == none || !class'APX_RepositionPlanner'.static.MobilityOffer(Soldier, Ability, HistoryIndex, Cache, Order)
        || !NormalInput(Soldier, Ability, Order))
        return INDEX_NONE;
    for (Index = 0; Index < Order.AvailableTargets.Length; ++Index)
    {
        if (Order.AvailableTargets[Index].AdditionalTargets.Length == 0
            && CoverDoor(Soldier, Ability, Order.AvailableTargets[Index].PrimaryTarget.ObjectID, HistoryIndex, Target))
        {
            Found = Index;
            ++Count;
        }
    }
    if (Count != 1 || !class'APX_NativeSkill'.static.CurrentActor(Soldier, Ability, HistoryIndex))
        return INDEX_NONE;
    return Found;
}

/** Preserve the toggle direction, target index and exact door after previews. */
static function bool Refresh(XComGameState_Unit Soldier, const out array<TTile> Path, int HistoryIndex,
    const out AvailableAction Order, int Slot, optional int ScreenTargetID)
{
    local AvailableAction Fresh;
    local int FreshSlot;

    if (ScreenTargetID > 0)
        FreshSlot = FindCoverSlot(Soldier, ScreenTargetID, HistoryIndex, Fresh);
    else
        FreshSlot = FindSlot(Soldier, Path, HistoryIndex, Fresh);
    return Slot >= 0 && Slot < Order.AvailableTargets.Length && FreshSlot == Slot
        && Fresh.AbilityObjectRef.ObjectID == Order.AbilityObjectRef.ObjectID
        && Fresh.AvailableTargets[Slot].PrimaryTarget.ObjectID == Order.AvailableTargets[Slot].PrimaryTarget.ObjectID;
}
