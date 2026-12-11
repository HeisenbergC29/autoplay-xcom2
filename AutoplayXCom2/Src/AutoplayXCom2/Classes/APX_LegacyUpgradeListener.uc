/** Read-only evidence for the two native screens bordering a Legacy upgrade.
 * These records are independent of the tactical recorder, which may have ended.
 */
class APX_LegacyUpgradeListener extends UIScreenListener dependsOn(UITacticalQuickLaunch_MapData, X2LadderUpgradeTemplate);

/** Scalar identities only. Native UI actors and game-state objects can keep the old world alive. */
var private string OfferScreenKey, LoadedScreenKey, OfferLadderPath;
/** Identity and ledger prefix observed before a possible manual choice. */
var private string OfferRun, OfferPrior;
var private int OfferLadderID, OfferRung, OfferLedgerCount;
var private name LeftOffer, RightOffer;

/** A bounded APXREC fragment per observation, with no tactical session dependency. */
var private string Observation;
var private int Sequence, ObservationSerial;

/** Record an offer or loaded squad from a native initialized screen. */
event OnInit(UIScreen Screen)
{
    ObserveUpgradeScreen(Screen);
}

/** Cover focus-first or reopened screens. The same instance is recorded once. */
event OnReceiveFocus(UIScreen Screen)
{
    ObserveUpgradeScreen(Screen);
}

/** Stock OnComplete appends the choice before popping the upgrade screen. */
event OnRemoved(UIScreen Screen)
{
    local XComGameState_LadderProgress Ladder;
    local string ScreenKey;

    if (Screen == none)
        return;
    ScreenKey = LegacyScreenKey(Screen);
    if (ScreenKey == OfferScreenKey)
    {
        Ladder = CurrentLadder();
        if (Ladder != none && Ladder.ObjectID == OfferLadderID && PathName(Ladder) == OfferLadderPath
            && Ladder.LadderRung == OfferRung && ReadLegacyRun(Ladder.LadderIndex) == OfferRun)
            ReadCommittedChoice(Ladder);
        OfferScreenKey = "";
        OfferLadderPath = "";
        OfferLadderID = 0;
    }
    if (ScreenKey == LoadedScreenKey)
        LoadedScreenKey = "";
}

/** The actor's full path and creation time identify an opening across callbacks.
 * The key is local to the listener and never written to the report. */
private static function string LegacyScreenKey(UIScreen Screen)
{
    return PathName(Screen) $ ":" $ Screen.CreationTime;
}

/** Dispatch the native Legacy screens and deduplicate init and focus callbacks. */
private function ObserveUpgradeScreen(UIScreen Screen)
{
    local string ScreenKey;

    if (UILadderUpgradeScreen(Screen) != none)
    {
        ScreenKey = LegacyScreenKey(Screen);
        if (ScreenKey != OfferScreenKey)
            ObserveOffers(ScreenKey);
    }
    else if (UILadderSoldierInfo(Screen) != none)
    {
        ScreenKey = LegacyScreenKey(Screen);
        if (ScreenKey != LoadedScreenKey)
            ObserveLoadedSquad(ScreenKey);
    }
}

/** Get the actual active Legacy state, as used by both native screens. */
private static function XComGameState_LadderProgress CurrentLadder()
{
    if (`XCOMHISTORY == none)
        return none;
    return XComGameState_LadderProgress(`XCOMHISTORY.GetSingleGameStateObjectForClass(
        class'XComGameState_LadderProgress', true));
}

/** Keep one stable pseudonymous key over native history replacement.
 * The native campaign start time and game index are carried into the next rung.
 */
private static function string ReadLegacyRun(int LadderIndex)
{
    local XComGameState_CampaignSettings Campaign;

    if (`XCOMHISTORY == none)
        return "";
    Campaign = XComGameState_CampaignSettings(`XCOMHISTORY.GetSingleGameStateObjectForClass(
        class'XComGameState_CampaignSettings', true));
    if (Campaign == none || Campaign.StartTime == "")
        return "";
    return "legacy-" $ class'XComEngine'.static.GetStringCRC(Campaign.StartTime $ ":" $ Campaign.GameIndex $ ":" $ LadderIndex);
}

/** Escape record and inventory-list delimiters in installed template names. */
private static function string LogToken(string Value)
{
    Value = Repl(Repl(Repl(Value, "|", "_"), ",", "_"), ":", "_");
    return Repl(Repl(Repl(Value, ">", "_"), Chr(13), "_"), Chr(10), "_");
}

/** Preserve order and repetitions in the observed progression selection ledger. */
private static function string ChoicePrefix(const out array<name> Upgrades, int Count)
{
    local int Index;
    local string Prefix;

    for (Index = 0; Index < Min(Count, Upgrades.Length); ++Index)
    {
        if (Index > 0)
            Prefix $= ",";
        Prefix $= LogToken(string(Upgrades[Index]));
    }
    return Prefix;
}

/** Assign an independent observation fragment for each callback snapshot. */
private function BeginObservation(string Run, int Rung, string Phase)
{
    local int Year, Month, Day, DayOfWeek, Hour, Minute, Second, Millisecond;
    local string Clock;

    GetSystemTime(Year, Month, DayOfWeek, Day, Hour, Minute, Second, Millisecond);
    Clock = string(Year) $ ":" $ Month $ ":" $ Day $ ":" $ Hour $ ":" $ Minute $ ":" $ Second $ ":" $ Millisecond;
    ++ObservationSerial;
    Observation = "legacy-upgrades-" $ Run $ "-" $ Rung $ "-" $ Phase $ "-" $ ObservationSerial
        $ "-" $ class'XComEngine'.static.GetStringCRC(Clock);
    Sequence = 0;
}

/** Write a member of the upgrade observation stream; tactical scores stay separate. */
private function WriteUpgradeRecord(string EventName, string Fields)
{
    ++Sequence;
    `log("APXREC|v=1|session=" $ Observation $ "|seq=" $ Sequence $ "|event=" $ EventName
        $ "|decision=0" $ Fields, true, 'AutoplayXCom2');
}

/** Record both native choices and the squad before the player makes a selection. */
private function ObserveOffers(string ScreenKey)
{
    local XComGameState_LadderProgress Ladder;
    local XComGameState_HeadquartersXCom HQ;
    local int Slot;
    local string Run;

    Ladder = CurrentLadder();
    if (Ladder == none || Ladder.LadderRung <= 0 || Ladder.LadderRung >= Ladder.LadderSize
        || Ladder.ProgressionUpgrades.Length > 32)
        return;
    Slot = Ladder.LadderRung - 1;
    if (Slot >= Ladder.ProgressionChoices1.Length || Slot >= Ladder.ProgressionChoices2.Length)
        return;
    Run = ReadLegacyRun(Ladder.LadderIndex);
    if (Run == "")
        return;
    OfferScreenKey = ScreenKey;
    OfferLadderPath = PathName(Ladder);
    OfferLadderID = Ladder.ObjectID;
    OfferRun = Run;
    OfferRung = Ladder.LadderRung;
    OfferLedgerCount = Ladder.ProgressionUpgrades.Length;
    OfferPrior = ChoicePrefix(Ladder.ProgressionUpgrades, OfferLedgerCount);
    LeftOffer = Ladder.ProgressionChoices1[Slot];
    RightOffer = Ladder.ProgressionChoices2[Slot];
    HQ = XComGameState_HeadquartersXCom(`XCOMHISTORY.GetSingleGameStateObjectForClass(
        class'XComGameState_HeadquartersXCom', true));
    BeginObservation(Run, OfferRung, "offers");
    WriteUpgradeRecord("legacy_upgrade_offers", "|legacy_run=" $ Run $ "|ladder_index=" $ Ladder.LadderIndex
        $ "|rung=" $ OfferRung $ "|prior=" $ OfferPrior $ "|offer_left=" $ LogToken(string(LeftOffer))
        $ "|offer_right=" $ LogToken(string(RightOffer)) $ SquadCoverage(HQ));
    RecordSquad(Ladder, HQ, none);
}

/** Confirm a hand selection only from a new native ledger entry for this screen. */
private function ReadCommittedChoice(XComGameState_LadderProgress Ladder)
{
    local string Status, Side, Chosen;
    local name Selection;

    Status = "unavailable";
    if (Ladder.ProgressionUpgrades.Length == OfferLedgerCount
        && ChoicePrefix(Ladder.ProgressionUpgrades, OfferLedgerCount) == OfferPrior)
        Status = "no_commit";
    else if (Ladder.ProgressionUpgrades.Length == OfferLedgerCount + 1
        && ChoicePrefix(Ladder.ProgressionUpgrades, OfferLedgerCount) == OfferPrior)
    {
        Selection = Ladder.ProgressionUpgrades[OfferLedgerCount];
        if (Selection != '' && (Selection == LeftOffer || Selection == RightOffer))
        {
            Chosen = LogToken(string(Selection));
            Status = "committed";
            if (LeftOffer == RightOffer)
                Side = "unknown";
            else if (Selection == LeftOffer)
                Side = "left";
            else
                Side = "right";
        }
    }
    BeginObservation(OfferRun, OfferRung, "choice");
    WriteUpgradeRecord("legacy_upgrade_choice", "|legacy_run=" $ OfferRun $ "|ladder_index=" $ Ladder.LadderIndex
        $ "|rung=" $ OfferRung $ "|prior=" $ OfferPrior $ "|choice_status=" $ Status
        $ "|choice=" $ Chosen $ "|side=" $ Side);
}

/** Read the exact next-mission StartState while the stock soldier screen shows it. */
private function ObserveLoadedSquad(string ScreenKey)
{
    local XComGameStateHistory History;
    local XComGameState StartState;
    local XComGameState_LadderProgress Ladder;
    local XComGameState_HeadquartersXCom HQ;
    local string Run, Prior, Choice;
    local int Last;

    History = `XCOMHISTORY;
    Ladder = CurrentLadder();
    if (Ladder == none || Ladder.LadderRung <= 1 || Ladder.LadderRung > Ladder.LadderSize)
        return;
    StartState = History.GetStartState();
    if (StartState == none)
        return;
    Ladder = XComGameState_LadderProgress(StartState.GetGameStateForObjectID(Ladder.ObjectID));
    HQ = XComGameState_HeadquartersXCom(History.GetSingleGameStateObjectForClass(class'XComGameState_HeadquartersXCom', true));
    if (Ladder == none || Ladder.LadderRung <= 1 || Ladder.LadderRung > Ladder.LadderSize
        || Ladder.ProgressionUpgrades.Length > 32)
        return;
    if (HQ != none)
        HQ = XComGameState_HeadquartersXCom(StartState.GetGameStateForObjectID(HQ.ObjectID));
    Run = ReadLegacyRun(Ladder.LadderIndex);
    if (Run == "")
        return;
    LoadedScreenKey = ScreenKey;
    Last = Ladder.ProgressionUpgrades.Length - 1;
    if (Last >= 0)
    {
        Prior = ChoicePrefix(Ladder.ProgressionUpgrades, Last);
        Choice = LogToken(string(Ladder.ProgressionUpgrades[Last]));
    }
    BeginObservation(Run, Ladder.LadderRung - 1, "loaded");
    WriteUpgradeRecord("legacy_upgrade_loaded", "|legacy_run=" $ Run $ "|ladder_index=" $ Ladder.LadderIndex
        $ "|rung=" $ (Ladder.LadderRung - 1) $ "|loaded_rung=" $ Ladder.LadderRung $ "|prior=" $ Prior
        $ "|carried_choice=" $ Choice $ SquadCoverage(HQ));
    RecordSquad(Ladder, HQ, StartState);
    RecordUpgradeRules(Ladder);
    WriteUpgradeRecord("legacy_upgrade_end", "");
}

/** Declare the native squad count and expose truncation explicitly. */
private static function string SquadCoverage(XComGameState_HeadquartersXCom HQ)
{
    if (HQ == none)
        return "|squad_count=-1|squad_complete=false";
    return "|squad_count=" $ HQ.Squad.Length $ "|squad_complete=" $ (HQ.Squad.Length <= 24);
}

/** Observe each native squad slot. StartState is set only for the loaded mission. */
private function RecordSquad(XComGameState_LadderProgress Ladder, XComGameState_HeadquartersXCom HQ, XComGameState StartState)
{
    local XComGameState_Unit UnitState;
    local array<name> Configurations;
    local string Fields, Base;
    local int Slot, UnitID;

    if (HQ == none)
        return;
    if (StartState != none)
        Configurations = ReadSquadConfigurations(Ladder);
    for (Slot = 0; Slot < Min(24, HQ.Squad.Length); ++Slot)
    {
        UnitID = HQ.Squad[Slot].ObjectID;
        UnitState = none;
        if (UnitID > 0 && StartState != none)
            UnitState = XComGameState_Unit(StartState.GetGameStateForObjectID(UnitID));
        else if (UnitID > 0)
            UnitState = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(UnitID));
        Fields = "|squad_slot=" $ Slot;
        if (UnitState == none || UnitState.GetMyTemplate() == none)
        {
            WriteUpgradeRecord("legacy_upgrade_unit", Fields $ "|unit_status=missing");
            continue;
        }
        if (UnitState.bMissionProvided || UnitState.GetMyTemplate().bIsCosmetic)
        {
            WriteUpgradeRecord("legacy_upgrade_unit", Fields $ "|unit_status=excluded");
            continue;
        }
        Base = "";
        if (Slot < Configurations.Length)
            Base = BaselineGear(Configurations[Slot], UnitState.GetSoldierClassTemplateName());
        WriteUpgradeRecord("legacy_upgrade_unit", Fields $ "|unit_status=observed"
            $ "|unit_template=" $ LogToken(string(UnitState.GetMyTemplateName()))
            $ "|soldier_class=" $ LogToken(string(UnitState.GetSoldierClassTemplateName()))
            $ "|alive=" $ UnitState.IsAlive() $ "|rank=" $ UnitState.GetRank() $ Base
            $ InventoryEvidence(UnitState, StartState));
    }
}

/** Match the stock next-rung squad configuration lookup used by the loader. */
private static function array<name> ReadSquadConfigurations(XComGameState_LadderProgress Ladder)
{
    local array<name> Configurations;

    if (Ladder.SquadProgressionName != "")
        Configurations = class'XComGameState_LadderProgress'.static.GetSquadProgressionMembers(
            Ladder.SquadProgressionName, Ladder.LadderRung);
    if (Ladder.LadderSquadName != '')
        class'UITacticalQuickLaunch_MapData'.static.GetSqaudMemberNames(Ladder.LadderSquadName, Configurations);
    return Configurations;
}

/** Read normal next-mission gear to distinguish automatic progression from a choice. */
private static function string BaselineGear(name Configuration, name SoldierClass)
{
    local ConfigurableSoldier Spec;
    local array<name> Gear;
    local name ItemName;
    local string Items;

    if (!class'UITacticalQuickLaunch_MapData'.static.GetConfigurableSoldierSpec(Configuration, Spec)
        || Spec.SoldierClassTemplate != SoldierClass)
        return "";
    Gear.AddItem(Spec.PrimaryWeaponTemplate);
    Gear.AddItem(Spec.SecondaryWeaponTemplate);
    Gear.AddItem(Spec.ArmorTemplate);
    Gear.AddItem(Spec.HeavyWeaponTemplate);
    Gear.AddItem(Spec.GrenadeSlotTemplate);
    if (Spec.GrenadeSlotTemplate == '' && SoldierClass == 'Grenadier')
        Gear.AddItem('FragGrenade');
    Gear.AddItem(Spec.UtilityItem1Template);
    Gear.AddItem(Spec.UtilityItem2Template);
    foreach Gear(ItemName)
    {
        if (ItemName != '')
            Items = AppendToken(Items, LogToken(string(ItemName)));
    }
    return "|base_known=true|base_gear=" $ Items;
}

/** Preserve list multiplicity and order without a trailing separator. */
private static function string AppendToken(string Items, string Value)
{
    if (Items == "")
        return Value;
    return Items $ "," $ Value;
}

/** Retain the installed item's native BaseItem lineage for higher-tier variants. */
private static function string EquipmentLineage(X2EquipmentTemplate Equipment, X2ItemTemplateManager Manager)
{
    local array<name> Seen;
    local string Lineage;

    while (Equipment != none && Manager != none && Seen.Length < 8
        && Seen.Find(Equipment.DataName) == INDEX_NONE)
    {
        Seen.AddItem(Equipment.DataName);
        if (Lineage != "")
            Lineage $= ">";
        Lineage $= LogToken(string(Equipment.DataName));
        if (Equipment.BaseItem == '')
            break;
        Equipment = X2EquipmentTemplate(Manager.FindItemTemplate(Equipment.BaseItem));
    }
    return Lineage;
}

/** Snapshot actual gear slots, item multiplicity and primary weapon attachments.
 * Explicitly mark missing item states or bounds rather than claiming absence.
 */
private static function string InventoryEvidence(XComGameState_Unit UnitState, XComGameState StartState)
{
    local X2ItemTemplateManager Manager;
    local XComGameState_Item Item;
    local X2EquipmentTemplate Equipment;
    local X2WeaponTemplate Weapon;
    local array<name> Attachments;
    local string Gear, Mods, Lineage;
    local int Index, Count, Slots;
    local bool bComplete, bSawPrimary;

    Manager = class'X2ItemTemplateManager'.static.GetItemTemplateManager();
    Count = UnitState.InventoryItems.Length;
    bComplete = Count <= 48 && Manager != none;
    Slots = -1;
    for (Index = 0; Index < Min(48, Count); ++Index)
    {
        Item = UnitState.GetItemGameState(UnitState.InventoryItems[Index], StartState, StartState != none);
        if (Item == none || Item.GetMyTemplate() == none)
        {
            bComplete = false;
            continue;
        }
        Equipment = X2EquipmentTemplate(Item.GetMyTemplate());
        Lineage = EquipmentLineage(Equipment, Manager);
        if (Lineage == "")
            Lineage = LogToken(string(Item.GetMyTemplateName()));
        Gear = AppendToken(Gear, string(Item.InventorySlot) $ ":" $ Lineage);
        if (Item.InventorySlot == eInvSlot_PrimaryWeapon)
        {
            if (bSawPrimary)
            {
                bComplete = false;
                continue;
            }
            bSawPrimary = true;
            Weapon = X2WeaponTemplate(Item.GetMyTemplate());
            if (Weapon != none)
                Slots = Weapon.NumUpgradeSlots;
            Attachments = Item.GetMyWeaponUpgradeTemplateNames();
            if (Attachments.Length > 16)
                bComplete = false;
            Mods = ChoicePrefix(Attachments, 16);
        }
    }
    return "|inventory_complete=" $ bComplete $ "|gear=" $ Gear $ "|primary_slots=" $ Slots $ "|attachments=" $ Mods;
}

/** Record installed template rules for prior and carried choices. The report
 * uses earlier rules to leave competing sources of identical gear explicit. */
private function RecordUpgradeRules(XComGameState_LadderProgress Ladder)
{
    local X2LadderUpgradeTemplateManager TemplateManager;
    local X2ItemTemplateManager ItemManager;
    local X2LadderUpgradeTemplate Template;
    local Upgrade Entry;
    local array<name> Seen;
    local name Selected, ItemName;
    local int Visited;

    TemplateManager = class'X2LadderUpgradeTemplateManager'.static.GetLadderUpgradeTemplateManager();
    ItemManager = class'X2ItemTemplateManager'.static.GetItemTemplateManager();
    if (TemplateManager == none || ItemManager == none)
    {
        WriteUpgradeRecord("legacy_upgrade_rules_gap", "|reason=template_manager_unavailable");
        return;
    }
    foreach Ladder.ProgressionUpgrades(Selected)
    {
        if (Seen.Find(Selected) != INDEX_NONE)
            continue;
        Seen.AddItem(Selected);
        Template = TemplateManager.FindUpgradeTemplate(Selected);
        if (Template == none || Template.Upgrades.Length > 48)
        {
            WriteUpgradeRecord("legacy_upgrade_rules_gap", "|template=" $ LogToken(string(Selected)) $ "|reason=template_unavailable");
            continue;
        }
        foreach Template.Upgrades(Entry)
        {
            foreach Entry.EquipmentNames(ItemName)
            {
                if (++Visited > 256)
                {
                    WriteUpgradeRecord("legacy_upgrade_rules_gap", "|reason=rule_budget");
                    return;
                }
                WriteUpgradeRecord("legacy_upgrade_rule", "|template=" $ LogToken(string(Selected))
                    $ "|class_filter=" $ LogToken(Entry.ClassFilter) $ DescribeUpgradeItem(ItemManager, ItemName));
            }
        }
    }
}

/** Classify the native template item without applying it or invoking equipment delegates. */
private static function string DescribeUpgradeItem(X2ItemTemplateManager Manager, name ItemName)
{
    local X2ItemTemplate Item;
    local X2EquipmentTemplate Equipment;
    local string Details;

    Details = "|item=" $ LogToken(string(ItemName));
    Item = Manager.FindItemTemplate(ItemName);
    Equipment = X2EquipmentTemplate(Item);
    if (Equipment != none)
        return Details $ "|item_kind=equipment|item_slot=" $ string(Equipment.InventorySlot);
    if (X2WeaponUpgradeTemplate(Item) != none)
        return Details $ "|item_kind=attachment|item_slot=eInvSlot_PrimaryWeapon";
    return Details $ "|item_kind=unknown";
}

defaultproperties
{
    ScreenClass=none
}
