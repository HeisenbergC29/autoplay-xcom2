/** One decision's qualified shots at two visible cone attackers. Select
 * at most one different opening. No plan survives the controller call.
 */
class APX_ConeSupport extends Object
    dependson(X2GameRuleset, XComGameState_Ability);

/** Summary of one ordering. Store scalar expectations before evaluating
 * another possible partner with the same opening slot.
 */
struct Opening
{
    var APX_ConeVolley Shot;
    var XComGameState_Unit Partner;
    var float Fatal, Loss, Net;
};

var private array<APX_ConeVolley> Rows;
var private array<XComGameState_Unit> Actors;
var private APX_ConeVolley Original;
var private Opening Baseline, PartnerFirst, Best;
var private bool bIncomplete;
var private int Life, HistoryIndex, PlayerID, SubjectID;
var private string Gate, Lines, RouteGate;
var privatewrite APX_ConeVolley Selected;

/** Stop before any squad work for a different visible group. Only the
 * existing two-source melee reader can certify the final comparison.
 */
static function bool Relevant(const out array<StateObjectReference> Visible)
{
    local XComGameState_Unit Enemy;
    local StateObjectReference Ref;

    if (`XCOMHISTORY == none || Visible.Length != 2 || Visible[0].ObjectID == Visible[1].ObjectID)
        return false;
    foreach Visible(Ref)
    {
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
        if (Enemy == none || Enemy.bRemoved || Enemy.bRemovedFromPlay || Enemy.GetMyTemplate() == none
            || !Enemy.IsMeleeOnly())
            return false;
    }
    return true;
}

/** Only verified stationary slots of the actor's winning weapon enter
 * this comparison. The normal chooser supplies the score for each target.
 */
private function bool AddRow(APX_Controller Driver, APX_TargetAlternative Review,
    XComGameState_Unit Soldier, XComGameState_Ability Ability, const out AvailableAction Action,
    int Slot, const out array<StateObjectReference> Visible)
{
    local APX_ConeVolley Row;
    local int TargetID;
    local float Score;

    if (!class'APX_LastSoldier'.static.IsShotCandidate(Soldier, Action, Slot, Visible))
        return false;
    TargetID = Action.AvailableTargets[Slot].PrimaryTarget.ObjectID;
    Score = Review.DirectValue(Ability.ObjectID, Slot, TargetID);
    if (!(Score > 2.0) || !Driver.CanUseAction(Soldier, Action, Slot))
        return false;
    Row = new(self) class'APX_ConeVolley';
    Row.Actor = Soldier;
    Row.Action = Action;
    Row.Slot = Slot;
    Row.Ability = Ability;
    Row.Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(TargetID));
    if (Row.Enemy == none || Row.Enemy.ObjectID != TargetID)
        return false;
    Row.Value = Score;
    Rows.AddItem(Row);
    return true;
}

/** Collect at most four distinct actors and eight links during the
 * existing squad pass. Never keep half of a weapon's target list.
 */
function Capture(APX_Controller Driver, APX_TargetAlternative Review, XComGameState_Unit Soldier,
    const out AvailableAction Action, int Slot, const out array<StateObjectReference> Visible)
{
    local XComGameState_Ability Ability;
    local int Index, Before;

    if (bIncomplete || Review == none || Soldier == none || Soldier.ActionPoints.Length == 0
        || Soldier.IsConcealed() || Soldier.IsMindControlled() || Soldier.ReserveActionPoints.Length > 0
        || Slot < 0 || Slot >= Action.AvailableTargets.Length || Action.AvailableTargets.Length > 2)
        return;
    Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Action.AbilityObjectRef.ObjectID));
    if (Ability == none || Ability.ObjectID != Action.AbilityObjectRef.ObjectID
        || Ability.bRemoved || Ability.GetMyTemplate() == none
        || (Ability.GetMyTemplateName() != 'StandardShot' && Ability.GetMyTemplateName() != 'SniperStandardFire'
            && Ability.GetMyTemplateName() != 'PistolStandardShot'))
        return;
    if (Actors.Length >= 4 || Actors.Find(Soldier) != INDEX_NONE
        || (Action.AvailableTargets.Length == 2 && Action.AvailableTargets[0].PrimaryTarget.ObjectID
            == Action.AvailableTargets[1].PrimaryTarget.ObjectID))
    {
        bIncomplete = true;
        return;
    }
    Before = Rows.Length;
    for (Index = 0; Index < Action.AvailableTargets.Length; ++Index)
    {
        if (!AddRow(Driver, Review, Soldier, Ability, Action, Index, Visible))
        {
            Rows.Length = Before;
            return;
        }
    }
    Actors.AddItem(Soldier);
}

/** The initial price reader checks the equipped item. At submission
 * require the same live weapon still in the same soldier's inventory.
 */
private static function bool SameWeapon(APX_ConeVolley Row)
{
    return Row.ItemID == 0 || (Row.ItemID == Row.Ability.SourceWeapon.ObjectID
        && Row.SourceItem != none && !Row.SourceItem.bRemoved
        && Row.SourceItem.OwnerStateObject.ObjectID == Row.Actor.ObjectID
        && Row.Actor.InventoryItems.Find('ObjectID', Row.ItemID) != INDEX_NONE
        && Row.Ability.GetSourceWeapon() == Row.SourceItem
        && `XCOMHISTORY.GetGameStateForObjectID(Row.ItemID) == Row.SourceItem);
}

/** Check the exact native slot, target conditions and private ownership
 * against this live turn. Never use a projected post-move target.
 */
private function bool Current(APX_Controller Driver, APX_ContactApproach Approach, APX_ConeVolley Row)
{
    local array<TTile> NoPath;

    return Approach.Ready(Driver, PlayerID, HistoryIndex, Row.Actor, false, NoPath, Row.Action, Row.Slot)
        && `XCOMHISTORY.GetGameStateForObjectID(Row.Ability.ObjectID) == Row.Ability
        && `XCOMHISTORY.GetGameStateForObjectID(Row.Enemy.ObjectID) == Row.Enemy
        && Row.Enemy.IsAlive() && !Row.Enemy.bRemoved && !Row.Enemy.bRemovedFromPlay
        && !Row.Actor.IsMindControlled() && !Row.Actor.IsConcealed() && Row.Actor.ReserveActionPoints.Length == 0
        && !Driver.HasAmbushStationaryHazard(Row.Actor)
        && !class'APX_MissionPlanner'.static.ShouldEvacuate(Row.Actor)
        && Row.Ability.GetMyTemplate() != none && Row.Ability.CanActivateAbility(Row.Actor) == 'AA_Success'
        && Row.Ability.GetMyTemplate().CheckTargetConditions(Row.Ability, Row.Actor, Row.Enemy) == 'AA_Success'
        && SameWeapon(Row);
}

/** Bind the original winning slot and charge at most one forecast per
 * link. Reuse the two surviving-source losses across all actors.
 */
private function bool Prepare(APX_Controller Driver, APX_ContactApproach Approach,
    APX_ConeRetreat Origin, XComGameState_Unit Soldier, const out AvailableAction Action, int Slot)
{
    local APX_ConeVolley Row;
    local bool bTimingOnly;

    foreach Rows(Row)
    {
        Gate = "unavailable";
        if (!Current(Driver, Approach, Row))
            return false;
        Gate = "unpriced";
        if (!Origin.ExportShot(Row))
            return false;
        if (Row.Heal < 0)
            bTimingOnly = true;
        Row.Remaining = Origin.RemainingAfter(Row.Enemy.ObjectID);
        if (Row.Remaining < 0)
            return false;
        if (Row.Actor == Soldier && Row.Ability.ObjectID == Action.AbilityObjectRef.ObjectID && Row.Slot == Slot
            && Row.Enemy.ObjectID == Action.AvailableTargets[Slot].PrimaryTarget.ObjectID)
            Original = Row;
        Lines = Lines $ "/" $ Row.Actor.ObjectID $ "." $ Row.Ability.ObjectID $ "." $ Row.ItemID
            $ "." $ Row.Enemy.ObjectID $ "." $ Row.Chance;
    }
    // Drop the post-turn damage tie-break for every ordering when
    // even one target's tick has known timing but unknown behavior.
    if (bTimingOnly)
    {
        foreach Rows(Row)
        {
            Row.bUnknownNet = true;
        }
    }
    Gate = "missing_winner";
    return Original != none;
}

/** Preserve the starting order at equal exposure. Within an ordering,
 * durable damage can break ties between partners or reply targets.
 */
private static function bool Improves(APX_ConeVolley Row, const out Opening Old)
{
    return Old.Shot == none || class'APX_ConeVolley'.static.Better(Row.Fatal, Row.Loss, Row.Net,
        Old.Fatal, Old.Loss, Old.Net);
}

/** Copy one mean before the next ordering reuses the same immutable rolls. */
private static function Remember(APX_ConeVolley Row, XComGameState_Unit Partner, out Opening Result)
{
    Result.Shot = Row;
    Result.Partner = Partner;
    Result.Fatal = Row.Fatal;
    Result.Loss = Row.Loss;
    Result.Net = Row.Net;
}

/** Build only continuations actually available to this partner. Either
 * target may be absent. Losing one live target must not invent another.
 */
private function bool Consider(APX_ConeVolley Shot, XComGameState_Unit Partner)
{
    local APX_ConeVolley Row, Same, Other;

    foreach Rows(Row)
    {
        if (Row.Actor != Partner)
            continue;
        if (Row.Enemy == Shot.Enemy)
            Same = Row;
        else
            Other = Row;
    }
    if (Partner != none && Same == none && Other == none)
        return false;
    if (!Shot.Evaluate(Life, Same, Other))
        return false;
    if (Shot == Original && Improves(Shot, Baseline))
        Remember(Shot, Partner, Baseline);
    if (Shot.Actor != Original.Actor && Improves(Shot, PartnerFirst))
        Remember(Shot, Partner, PartnerFirst);
    if (Improves(Shot, Best))
        Remember(Shot, Partner, Best);
    return true;
}

/** Compare both orders with each actual partner. No third-party pairs
 * and no replacing the original order for a damage-only advantage.
 */
private function bool Choose()
{
    local APX_ConeVolley Row;
    local XComGameState_Unit Partner;

    Gate = "inconsistent";
    foreach Rows(Row)
    {
        if (Actors.Length == 1)
        {
            if (!Consider(Row, none))
                return false;
        }
        else if (Row.Actor == Original.Actor)
        {
            foreach Actors(Partner)
            {
                if (Partner != Original.Actor && !Consider(Row, Partner))
                    return false;
            }
        }
        else if (!Consider(Row, Original.Actor))
            return false;
    }
    Gate = "keep";
    if (Baseline.Shot == none || Best.Shot == none || Best.Shot == Original
        || !class'APX_ConeVolley'.static.Better(Best.Fatal, Best.Loss, 0.0, Baseline.Fatal, Baseline.Loss, 0.0))
        return false;
    Gate = "support";
    if (Actors.Length == 1)
        Gate = "fresh_target";
    Selected = Best.Shot;
    return true;
}

/** A missing path permits support. A verified retreat, a potentially
 * saving original shot, a mission priority or an unknown origin does not.
 * Decline an incomplete pair without changing the existing order.
 */
function bool Evaluate(APX_Controller Driver, APX_ContactApproach Approach, APX_ConeRetreat Origin,
    int DecisionIndex, XComGameState_Unit Soldier, const out AvailableAction Action, int Slot)
{
    HistoryIndex = DecisionIndex;
    Gate = "incomplete";
    if (Soldier == none || Origin == none || !Origin.bSupportWindow || Original != none)
        return false;
    SubjectID = Soldier.ObjectID;
    RouteGate = Origin.Reason;
    if (bIncomplete)
        return false;
    Gate = "no_partner";
    if (Rows.Length < 2 || Actors.Find(Soldier) == INDEX_NONE)
        return false;
    PlayerID = Soldier.GetAssociatedPlayerID();
    Life = int(Soldier.GetCurrentStat(eStat_HP));
    if (!Prepare(Driver, Approach, Origin, Soldier, Action, Slot))
        return false;
    return Choose();
}

/** Recheck both sides at the submission gate. An expired reply invalidates
 * the change of opening, never authorizes a fallback using the old frame.
 */
function bool Ready(APX_Controller Driver, APX_ContactApproach Approach)
{
    local APX_ConeVolley Row;

    if (Selected == none)
        return true;
    foreach Rows(Row)
    {
        if ((Row.Actor == Selected.Actor || Row.Actor == Best.Partner) && !Current(Driver, Approach, Row))
            return false;
    }
    return Approach.CurrentMap() && Driver.IsCurrentAidDecision(HistoryIndex);
}

/** Serialize one conditional policy. Probabilities refer to exposure
 * assuming ordinary attacks land, never to the enemy's targeting intent.
 */
private static function string Policy(const out Opening Result)
{
    local int PartnerID;

    if (Result.Shot == none)
        return "-";
    if (Result.Partner != none)
        PartnerID = Result.Partner.ObjectID;
    return string(Result.Shot.Actor.ObjectID) $ "/" $ Result.Shot.Enemy.ObjectID $ "/" $ PartnerID
        $ "/" $ Result.Fatal $ "/" $ Result.Loss $ "/" $ Result.Net;
}

/** Freeze the exact selected order independently of its later result. */
function string Describe(XComGameState_Unit Soldier, const out AvailableAction Action, int Slot)
{
    return "history=" $ HistoryIndex @ "reason=" $ Gate @ "unit=" $ Soldier.ObjectID
        @ "ability_id=" $ Action.AbilityObjectRef.ObjectID @ "target=" $ Action.AvailableTargets[Slot].PrimaryTarget.ObjectID
        @ "subject=" $ SubjectID @ "route=" $ RouteGate @ "offers=" $ Lines
        @ "baseline=" $ Policy(Baseline) @ "partner_first=" $ Policy(PartnerFirst)
        @ "best=" $ Policy(Best);
}
