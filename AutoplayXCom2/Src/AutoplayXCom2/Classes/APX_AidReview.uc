/** A single caster's optional, read-only record for the current squad decision.
 * Observe the native offer and the existing scoring pass, never run it again.
 * The controller discards this object after copying the deferred text.
 */
class APX_AidReview extends Object
    dependson(X2GameRuleset, X2TacticalGameRulesetDataStructures);

var private APX_Controller Driver;
var private XComGameState_Unit Caster;
var private int Frame, PlayerID, Count, ChosenSlot;
var privatewrite int AbilityID;
var private string Gate, NativeDetail, ContactDetail, WinnerDetail, ChoiceDetail;
var private array<string> Rows;

/** Identify an installed Aid even when the rules cache omits the action. */
static function APX_AidReview Open(APX_Controller OwnerDriver, XComGameState_Unit Soldier, int HistoryIndex)
{
    local StateObjectReference ID;
    local APX_AidReview Review;

    ID = Soldier.FindAbility('AidProtocol');
    if (ID.ObjectID <= 0)
        return none;
    Review = new(OwnerDriver) class'APX_AidReview';
    Review.Driver = OwnerDriver;
    Review.Caster = Soldier;
    Review.Frame = HistoryIndex;
    Review.PlayerID = Soldier.GetAssociatedPlayerID();
    Review.AbilityID = ID.ObjectID;
    Review.Gate = "cache_missing";
    Review.ChosenSlot = INDEX_NONE;
    return Review;
}

/** Never attribute a score to a changed owner, replaced unit or different history. */
private function bool Current()
{
    local XComGameState_Ability Ability;

    if (!Driver.IsCurrentAidDecision(Frame) || `TACTICALRULES == none || PlayerID <= 0
        || `TACTICALRULES.GetLocalClientPlayerObjectID() != PlayerID
        || `TACTICALRULES.GetCachedUnitActionPlayerRef().ObjectID != PlayerID
        || Caster.GetAssociatedPlayerID() != PlayerID
        || `XCOMHISTORY.GetGameStateForObjectID(Caster.ObjectID) != Caster)
        return false;
    Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(AbilityID));
    return Ability != none && !Ability.bRemoved && Ability.ObjectID == AbilityID
        && Ability.OwnerStateObject.ObjectID == Caster.ObjectID && Ability.GetMyTemplateName() == 'AidProtocol';
}

/** Check the native cache stamp before admitting any observations. */
function ReadCache(const out GameRulesCache_Unit Cache)
{
    Gate = "interrupted";
    if (Cache.UnitObjectRef.ObjectID == Caster.ObjectID && Cache.LastUpdateHistoryIndex == Frame && Current())
        Gate = "offer_missing";
}

/** Called before filtering unavailable actions. Repeated entries for one
 * ability are ambiguous, so never mix their targets in the report.
 */
function ReadOffer(const out AvailableAction Candidate)
{
    if (Gate == "interrupted")
        return;
    if (Gate != "offer_missing")
    {
        Gate = "ambiguous";
        return;
    }
    Count = Candidate.AvailableTargets.Length;
    NativeDetail = "code=" $ Candidate.AvailableCode @ "input=" $ string(Candidate.bInputTriggered)
        @ "free=" $ string(Candidate.bFreeAim) @ "targets=" $ Count;
    Gate = "unexamined";
    if (Candidate.AvailableCode != 'AA_Success' || !Candidate.bInputTriggered || Candidate.bFreeAim)
        Gate = "unavailable";
    else if (Count == 0)
        Gate = "no_targets";
}

/** Distinguish zero relevant threats from incomplete contact recognition. */
function BeginTargets(int ID, bool bUnknown)
{
    if (ID != AbilityID)
        Gate = "ambiguous";
    if (Gate != "unexamined")
        return;
    Gate = "scored";
    ContactDetail = "uncertain=" $ string(bUnknown);
    if (Count > 16)
        Gate = "limited";
}

/** Store an actual failed recipient check without invented zero-valued stats. */
function Reject(int TargetID, string Reason)
{
    local string Detail;

    if (Gate == "scored" && Rows.Length < 16)
    {
        Detail = TargetID $ "," $ Reason;
        Rows.AddItem(Detail);
    }
}

/** Store the inputs in HP and tactical risk units. The exposed risk can
 * have a floor of six for a verified displacement or control effect.
 */
function Price(int TargetID, float Health, float Maximum, int Threats, float Risk, float Value,
    APX_AidExposure Exposure, float KitValue)
{
    local string Detail;
    local float Ordinary, Bonus, GunValue;
    local int PullID, BindID, DefensePoints;

    if (Gate != "scored" || Rows.Length >= 16)
        return;
    Ordinary = Risk;
    Bonus = 0.0;
    GunValue = 0.0;
    PullID = 0;
    BindID = 0;
    DefensePoints = 0;
    if (Exposure != none)
    {
        Ordinary = Exposure.OrdinaryRisk;
        Bonus = Exposure.Bonus;
        GunValue = Exposure.GunValue;
        PullID = Exposure.PullID;
        BindID = Exposure.BindID;
        DefensePoints = Exposure.Defense;
    }
    Detail = "qualified";
    if (Threats == 0)
        Detail = "no_threat";
    else if (Risk < 6.0)
        Detail = "below_threshold";
    Detail = TargetID $ "," $ Detail $ "," $ Health $ "," $ Maximum $ "," $ Threats $ "," $ Ordinary
        $ "," $ Risk $ "," $ Bonus $ "," $ PullID $ "," $ BindID $ "," $ Value $ "," $ DefensePoints;
    if (GunValue > 0.0 || KitValue > 0.0)
        Detail = Detail $ "," $ GunValue $ "," $ KitValue;
    Rows.AddItem(Detail);
}

/** The planner projects an attack only for the highest positive recipient. */
function SelectRecipient(int Slot, int FollowID, int FollowTarget, float Retained, float Total)
{
    if (Gate != "scored")
        return;
    ChosenSlot = Slot;
    WinnerDetail = "retained=" $ Retained @ "follow=" $ FollowID @ "follow_target=" $ FollowTarget @ "total=" $ Total;
}

/** Freeze the caster's combat winner before mission movement and squad competition. */
function EndScan(bool bFound, int ID, int Slot, float Score)
{
    ChoiceDetail = "local_id=0";
    if (bFound)
        ChoiceDetail = "local_id=" $ ID @ "local_slot=" $ Slot @ "local_score=" $ Score;
}

/** Discard partial rows on interruption. A missing cache has no native code. */
private function string Header()
{
    local string Detail;

    if (!Current() || (Gate == "scored" && Rows.Length != Count))
        Gate = "interrupted";
    Detail = "history=" $ Frame @ "unit=" $ Caster.ObjectID @ "player=" $ PlayerID
        @ "ability_id=" $ AbilityID @ "gate=" $ Gate;
    if (Gate == "interrupted" || Gate == "ambiguous" || Gate == "cache_missing")
        return Detail;
    Detail = Detail @ NativeDetail @ ChoiceDetail;
    if (Gate == "scored")
        Detail = Detail @ ContactDetail @ "best=" $ ChosenSlot @ WinnerDetail;
    return Detail;
}

/** At most four short, independently numbered chunks per offer. The
 * recorder gives orders priority. Missing chunks invalidate the whole set.
 */
function Queue(APX_MissionRecorder Recorder)
{
    local int Index;
    local string Detail, Prefix;

    Prefix = Header();
    if (Gate != "scored")
    {
        Recorder.QueueRoutineOverwatchMarker("aid_offer", Prefix);
        return;
    }
    for (Index = 0; Index < Rows.Length; ++Index)
    {
        if (Index % 4 == 0)
            Detail = Prefix @ "offset=" $ Index;
        Detail = Detail @ "slot_" $ Index $ "=" $ Rows[Index];
        if (Index % 4 == 3 || Index + 1 == Rows.Length)
            Recorder.QueueRoutineOverwatchMarker("aid_offer", Detail);
    }
}

/** Record the last plan before dispatch. The separate chosen event provides
 * the actual receipt, including native failure or a delayed move.
 */
static function string Plan(int HistoryIndex, int UnitID, bool bMove, bool bArea,
    int ActionID, int Slot, float Score)
{
    local string Detail;

    Detail = "history=" $ HistoryIndex @ "unit=" $ UnitID @ "score=" $ Score;
    if (bMove)
        return Detail @ "plan=move";
    if (bArea)
        return Detail @ "plan=area ability_id=" $ ActionID;
    return Detail @ "plan=action ability_id=" $ ActionID @ "target_index=" $ Slot;
}
