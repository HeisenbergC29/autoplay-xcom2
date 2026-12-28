/** Freeze the selected input before diagnostics and verify its live owner and resources before dispatch. */
class APX_OrderGuard extends Object
    dependson(X2GameRuleset, X2TacticalGameRulesetDataStructures, XGTacticalGameCoreNativeBase);

var XComGameState_Ability Selected;
var name InputName;
var XComGameState_Item Weapon, Ammo;
var int WeaponID, AmmoID;
var XComWorldData MapData;
var int MapVersion;

/** Capture exact state objects. Equal names cannot substitute for a different launcher or grenade. */
function Capture(XComGameState_Unit Soldier, bool bMove, const out AvailableAction Order)
{
    local int InputID;

    if (Soldier == none || `XCOMHISTORY == none || `XWORLD == none)
        return;
    MapData = `XWORLD;
    MapVersion = MapData.NumRebuilds;
    InputID = Order.AbilityObjectRef.ObjectID;
    if (bMove)
        InputID = Soldier.FindAbility('StandardMove').ObjectID;
    Selected = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(InputID));
    if (Selected == none)
        return;
    InputName = Selected.GetMyTemplateName();
    WeaponID = Selected.SourceWeapon.ObjectID;
    AmmoID = Selected.SourceAmmo.ObjectID;
    Weapon = Selected.GetSourceWeapon();
    Ammo = Selected.GetSourceAmmo();
}

/** Require a referenced source to remain equipped by the actor and to resolve to the same live object. */
static function bool SameItem(XComGameState_Unit Soldier, int ExpectedID, XComGameState_Item Before, XComGameState_Item Current)
{
    if (ExpectedID == 0)
        return Before == none && Current == none;
    return ExpectedID > 0 && Current != none && Current == Before && Current.ObjectID == ExpectedID
        && !Current.bRemoved && !Current.bMergedOut && Current.OwnerStateObject.ObjectID == Soldier.ObjectID
        && Soldier.InventoryItems.Find('ObjectID', ExpectedID) != INDEX_NONE
        && class'X2TacticalGameRulesetDataStructures'.static.InventorySlotIsEquipped(Current.InventorySlot)
        && `XCOMHISTORY.GetGameStateForObjectID(ExpectedID) == Current;
}

/** A launcher needs a distinct round. A throw uses the grenade itself. Never guess from a template name. */
function bool SameSources(XComGameState_Unit Soldier)
{
    if (Selected.SourceWeapon.ObjectID != WeaponID || Selected.SourceAmmo.ObjectID != AmmoID
        || !SameItem(Soldier, WeaponID, Weapon, Selected.GetSourceWeapon())
        || !SameItem(Soldier, AmmoID, Ammo, Selected.GetSourceAmmo()))
        return false;
    if (Selected.GetMyTemplateName() == 'LaunchGrenade')
        return Weapon != none && Ammo != none && WeaponID != AmmoID && X2GrenadeTemplate(Ammo.GetMyTemplate()) != none;
    if (Selected.GetMyTemplateName() == 'ThrowGrenade')
        return Weapon != none && Ammo == none && X2GrenadeTemplate(Weapon.GetMyTemplate()) != none;
    return true;
}

/** Bind the original primary and ordered secondary list. A genuinely targetless input uses INDEX_NONE. */
static function bool SameSlot(const out AvailableAction Planned, const out AvailableAction Fresh, int Slot)
{
    local int Index;

    if (Slot == INDEX_NONE)
        return Planned.AvailableTargets.Length == 0 && Fresh.AvailableTargets.Length == 0;
    if (Slot < 0 || Slot >= Planned.AvailableTargets.Length || Slot >= Fresh.AvailableTargets.Length
        || Planned.AvailableTargets[Slot].PrimaryTarget.ObjectID != Fresh.AvailableTargets[Slot].PrimaryTarget.ObjectID
        || Planned.AvailableTargets[Slot].AdditionalTargets.Length != Fresh.AvailableTargets[Slot].AdditionalTargets.Length)
        return false;
    for (Index = 0; Index < Planned.AvailableTargets[Slot].AdditionalTargets.Length; ++Index)
    {
        if (Planned.AvailableTargets[Slot].AdditionalTargets[Index].ObjectID
            != Fresh.AvailableTargets[Slot].AdditionalTargets[Index].ObjectID)
            return false;
    }
    return true;
}

/** Free-aim attacks have a synthesized slot rechecked by the area planner. Other inputs retain the cache slot. */
function bool SameOrder(XComGameState_Unit Soldier, const out AvailableAction Planned, const out AvailableAction Fresh,
    int Slot, bool bArea, const out array<vector> Locations)
{
    local vector Center;

    if (!Planned.bInputTriggered || Planned.AvailableCode != 'AA_Success'
        || Planned.AbilityObjectRef.ObjectID != Selected.ObjectID || Planned.bFreeAim != Fresh.bFreeAim)
        return false;
    if (bArea)
        return Fresh.bFreeAim && Locations.Length == 1 && Slot == 0 && Planned.AvailableTargets.Length == 1
            && Planned.AvailableTargets[0].PrimaryTarget.ObjectID == 0 && Fresh.AvailableTargets.Length == 0;
    if (!SameSlot(Planned, Fresh, Slot))
        return false;
    if (!Fresh.bFreeAim)
        return Locations.Length == 0;
    if (Locations.Length != 1)
        return false;
    if (Selected.GetMyTemplateName() == 'Grapple')
        return Slot == INDEX_NONE;
    // Copy only after validating the exact number of free-aim locations.
    Center = Locations[0];
    return Selected.GetMyTemplateName() == 'PlaceEvacZone'
        && class'APX_EvacPlanner'.static.AreaIsSafe(Soldier, MapData.GetTileCoordinatesFromPosition(Center));
}

/** Only an actual player input from the current unit cache may proceed. Avoid ambiguous duplicate rows. */
function bool ReadCurrent(XComGameState_Unit Soldier, int HistoryIndex, out AvailableAction Fresh)
{
    local GameRulesCache_Unit Cache;
    local AvailableAction Candidate;
    local int Count;

    if (!class'APX_NativeSkill'.static.CurrentActor(Soldier, Selected, HistoryIndex)
        || `TACTICALRULES.UnitActionPlayerIsAI() || Soldier.bDisabled || Soldier.GetMyTemplate() == none
        || Soldier.GetMyTemplate().bIsCosmetic || Selected.GetMyTemplate() == none || Selected.GetMyTemplate().bIsPassive
        || Selected.GetMyTemplateName() != InputName || !Selected.IsAbilityInputTriggered() || !SameSources(Soldier)
        || !`TACTICALRULES.GetGameRulesCache_Unit(Soldier.GetReference(), Cache)
        || Cache.UnitObjectRef.ObjectID != Soldier.ObjectID || Cache.LastUpdateHistoryIndex != HistoryIndex)
        return false;
    foreach Cache.AvailableActions(Candidate)
    {
        if (Candidate.AbilityObjectRef.ObjectID == Selected.ObjectID)
        {
            Fresh = Candidate;
            ++Count;
        }
    }
    return Count == 1 && Fresh.bInputTriggered && Fresh.AvailableCode == 'AA_Success'
        && Selected.IsAbilityFreeAiming() == Fresh.bFreeAim
        && Selected.CanActivateAbility(Soldier) == 'AA_Success';
}

/** The move helper resolves the visualizer's ID. Verify it and the planned origin before touching waypoints. */
function bool SameMove(XComGameState_Unit Soldier, const out array<TTile> Path)
{
    local XGUnit Visual;

    Visual = XGUnit(Soldier.GetVisualizer());
    return Visual != none && Visual.ObjectID == Soldier.ObjectID && Path.Length > 1
        && Path[0] == Soldier.TileLocation && Path[Path.Length - 1] != Path[0]
        && Selected.GetMyTemplateName() == 'StandardMove' && Soldier.FindAbility('StandardMove').ObjectID == Selected.ObjectID
        && Soldier.NumActionPointsForMoving() > 0;
}

/** Recheck after all previews. Intelligence about any other unit grants no permission to submit on its behalf. */
function bool Confirm(XComGameState_Unit Soldier, int HistoryIndex, bool bMove, const out array<TTile> Path,
    const out AvailableAction Planned, int Slot, bool bArea, const out array<vector> Locations)
{
    local AvailableAction Fresh;

    if (MapData == none || MapData != `XWORLD || MapData.NumRebuilds != MapVersion
        || !ReadCurrent(Soldier, HistoryIndex, Fresh))
        return false;
    if (bMove)
    {
        if (bArea || !SameMove(Soldier, Path))
            return false;
    }
    else if (!SameOrder(Soldier, Planned, Fresh, Slot, bArea, Locations))
        return false;
    return MapData == `XWORLD && MapData.NumRebuilds == MapVersion
        && class'APX_NativeSkill'.static.CurrentActor(Soldier, Selected, HistoryIndex);
}
