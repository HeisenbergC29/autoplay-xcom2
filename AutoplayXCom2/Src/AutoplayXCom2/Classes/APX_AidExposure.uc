/** A short-lived view of defense-sensitive displacement from visible enemies.
 * Use declarations and geometry only. No ability activation, enemy resources,
 * hidden orders or temporary edits to game history are needed.
 */
class APX_AidExposure extends Object
    dependson(X2GameRuleset);

/** One installed aimed pull. Distances use SDK world units. BindID is nonzero
 * only for an installed, same-target follow-up with sustained control.
 */
struct PullLane
{
    var int EnemyID, AbilityID, FollowupID, BindID, TargetMask;
    var name ChainGate;
    var float Minimum, Maximum;
};

var private array<PullLane> Lanes;
var private array<int> PullOnly;
var private int Defense;
var privatewrite int DecisionIndex;
var int PullID, BindID;
var float Bonus;

/** Detect exact primary effects for which a miss prevents displacement.
 * Ignore custom chance functions instead of executing them in the planner.
 */
static function bool HitDependentPull(X2AbilityTemplate Template)
{
    local X2Effect Effect;

    if (Template.AbilityTargetEffects.Length > 32)
        return false;
    foreach Template.AbilityTargetEffects(Effect)
    {
        if (Effect != none && Effect.Class == class'X2Effect_GetOverHere')
            return Effect.bApplyOnHit && !Effect.bApplyOnMiss && Effect.ApplyChanceFn == none
                && (Effect.ApplyChance == 0 || Effect.ApplyChance == 100);
    }
    return false;
}

/** Collect primary aimed pull IDs before running the detailed reader. If an
 * ordinary aimed attack or unclassified roll coexists, keep its baseline
 * exposure even when this particular pull is out of range.
 */
static function bool CollectPulls(XComGameState_Unit Enemy, out array<int> Candidates)
{
    local StateObjectReference Ref;
    local XComGameState_Ability Ability;
    local X2AbilityTemplate Template;
    local int Mode;
    local bool bOther;

    Candidates.Length = 0;
    if (Enemy.Abilities.Length > 128)
        return false;
    foreach Enemy.Abilities(Ref)
    {
        Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
        if (Ability == none || Ability.bRemoved || Ability.OwnerStateObject.ObjectID != Enemy.ObjectID)
        {
            bOther = true;
            continue;
        }
        Template = Ability.GetMyTemplate();
        Mode = class'APX_AidTiming'.static.AimMode(Template);
        if (Mode == 0)
            continue;
        if (Mode == 1 && HitDependentPull(Template))
            Candidates.AddItem(Ref.ObjectID);
        else
            bOther = true;
    }
    return !bOther && Candidates.Length > 0;
}

/** Require a verified on-hit single target with loaded range bounds.
 * Unknown weapon gates and unmodeled target predicates receive no bonus.
 */
static function bool Supported(int Start, const out array<float> Values, const out array<int> Status)
{
    if (Start < 0 || Start + class'APX_UnitStats'.const.PullFactCount > Status.Length
        || Values.Length != Status.Length)
        return false;
    return Status[Start + class'APX_UnitStats'.const.PullEffect] == 1
        && Status[Start + class'APX_UnitStats'.const.PullOnHit] == 1
        && Values[Start + class'APX_UnitStats'.const.PullOnHit] == 1.0
        && Status[Start + class'APX_UnitStats'.const.PullSingleTarget] == 1
        && Status[Start + class'APX_UnitStats'.const.PullWeaponRangeGate] == 1
        && Values[Start + class'APX_UnitStats'.const.PullWeaponRangeGate] == 0.0
        && Status[Start + class'APX_UnitStats'.const.PullTargetUnmodeled] == 1
        && Values[Start + class'APX_UnitStats'.const.PullTargetUnmodeled] == 0.0
        && Status[Start + class'APX_UnitStats'.const.PullTargetFlags] == 1
        && Status[Start + class'APX_UnitStats'.const.PullMinRange] == 1
        && Status[Start + class'APX_UnitStats'.const.PullMaxRange] == 1
        && Values[Start + class'APX_UnitStats'.const.PullMaxRange] > 0.0;
}

/** Resolve installed chains once per visible source, never once per tile.
 * Incomplete facts preserve ordinary risk. Overflow cancels special scoring.
 */
function bool AddEnemy(XComGameState_Unit Observer, XComGameState_Unit Enemy, int HistoryIndex)
{
    local array<int> Candidates, IDs, Followups, Status;
    local array<name> Names;
    local array<name> ChainGates;
    local array<float> Values;
    local int ID, Row, Start, Before;
    local bool bOnly;
    local PullLane Lane;

    bOnly = CollectPulls(Enemy, Candidates);
    if (Candidates.Length == 0)
        return true;
    if (!class'APX_UnitStats'.static.ReadUnitPullFacts(`XCOMHISTORY, HistoryIndex,
        Observer.ObjectID, Enemy.ObjectID, IDs, Names, Followups, Values, Status, ChainGates)
        || IDs.Length != Followups.Length || IDs.Length != ChainGates.Length
        || Values.Length != IDs.Length * class'APX_UnitStats'.const.PullFactCount)
        return true;
    Before = Lanes.Length;
    foreach Candidates(ID)
    {
        Row = IDs.Find(ID);
        Start = Row * class'APX_UnitStats'.const.PullFactCount;
        if (!Supported(Start, Values, Status))
            continue;
        if (Lanes.Length >= 32)
            return false;
        Lane.EnemyID = Enemy.ObjectID;
        Lane.AbilityID = ID;
        Lane.Minimum = Values[Start + class'APX_UnitStats'.const.PullMinRange];
        Lane.Maximum = Values[Start + class'APX_UnitStats'.const.PullMaxRange];
        Lane.TargetMask = int(Values[Start + class'APX_UnitStats'.const.PullTargetFlags]);
        Lane.ChainGate = ChainGates[Row];
        Lane.FollowupID = Followups[Row];
        Lane.BindID = 0;
        if (Lane.ChainGate == 'declared' && Lane.FollowupID > 0
            && Status[Start + class'APX_UnitStats'.const.PullChainedControl] == 1)
            Lane.BindID = Lane.FollowupID;
        Lanes.AddItem(Lane);
    }
    if (bOnly && Lanes.Length - Before == Candidates.Length)
        PullOnly.AddItem(Enemy.ObjectID);
    return true;
}

/** Capture the supported subset of already visible contacts for one cast.
 * Missing, stale or oversized evidence falls back to ordinary Aid scoring.
 */
static function APX_AidExposure Capture(XComGameState_Unit Observer, XComGameState_Ability Ability,
    const out array<StateObjectReference> Contacts)
{
    local APX_AidExposure View;
    local StateObjectReference Ref;
    local XComGameState_Unit Enemy;
    local int HistoryIndex, BonusPoints;

    if (Observer == none || Ability == none || `XCOMHISTORY == none || `XWORLD == none
        || Contacts.Length == 0 || Contacts.Length > 16 || Observer.HasSoldierAbility('ThreatAssessment'))
        return none;
    BonusPoints = class'APX_AidTiming'.static.InstalledDefense(Ability);
    if (BonusPoints <= 0)
        return none;
    HistoryIndex = `XCOMHISTORY.GetCurrentHistoryIndex();
    View = new class'APX_AidExposure';
    View.Defense = BonusPoints;
    View.DecisionIndex = HistoryIndex;
    foreach Contacts(Ref)
    {
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
        if (class'APX_CombatPlanner'.static.IsVisibleHostile(Observer, Enemy, Contacts)
            && !Enemy.bRemovedFromPlay && !View.AddEnemy(Observer, Enemy, HistoryIndex))
            return none;
    }
    if (View.Lanes.Length == 0 || `XCOMHISTORY.GetCurrentHistoryIndex() != HistoryIndex)
        return none;
    return View;
}

/** Match a frozen risk sample to its original source. Leave a missing
 * lane unpriced. A resolved follow-up can still fail the control checks.
 */
function string DescribePull(string Prefix, int AbilityID)
{
    local int Index;

    if (AbilityID <= 0)
        return "";
    Index = Lanes.Find('AbilityID', AbilityID);
    if (Index == INDEX_NONE)
        return "";
    return Prefix $ "_enemy=" $ Lanes[Index].EnemyID @ Prefix $ "_link=" $ Lanes[Index].FollowupID
        @ Prefix $ "_chain=" $ Lanes[Index].ChainGate;
}

/** Check the target exclusions declared by this specific displacement.
 * The caller already restricts evaluation to eligible friendly soldiers.
 */
static function bool AllowsTarget(XComGameState_Unit Soldier, int Mask)
{
    return !(((Mask & class'APX_UnitStats'.const.PullTargetRobotic) != 0 && Soldier.IsRobotic())
        || ((Mask & class'APX_UnitStats'.const.PullTargetAlien) != 0 && Soldier.IsAlien())
        || ((Mask & class'APX_UnitStats'.const.PullTargetLarge) != 0 && Soldier.UnitSize > 1)
        || ((Mask & class'APX_UnitStats'.const.PullTargetImpaired) != 0 && Soldier.IsImpaired())
        || ((Mask & class'APX_UnitStats'.const.PullTargetStasis) != 0 && Soldier.IsInStasis())
        || ((Mask & class'APX_UnitStats'.const.PullTargetBound) != 0
            && Soldier.IsUnitAffectedByEffectName(class'X2AbilityTemplateManager'.default.BoundName))
        || ((Mask & class'APX_UnitStats'.const.PullTargetCarry) != 0
            && Soldier.IsUnitAffectedByEffectName(class'X2Ability_CarryUnit'.default.CarryUnitEffectName))
        || ((Mask & class'APX_UnitStats'.const.PullTargetVoidConduit) != 0
            && Soldier.IsUnitAffectedByEffectName(class'X2Effect_PersistentVoidConduit'.default.EffectName)));
}

/** Scale opportunity cost by the installed defense increment, capped at 40.
 * These are ranking weights for displacement and possible loss of actions,
 * not a prediction of the hit roll, native AP loss or mission points.
 */
static function float ControlValue(int DefensePoints, bool bChained)
{
    local float Weight;

    Weight = 12.0;
    if (bChained)
        Weight += 24.0;
    return Weight * FClamp(float(DefensePoints), 0.0, 40.0) / 100.0;
}

/** A clear line between current tile centers estimates a possible pull.
 * Keep only the strongest consequence, even for multiple loaded variants.
 */
function bool Threatens(XComGameState_Unit Enemy, XComGameState_Unit Soldier, TTile Tile)
{
    local PullLane Lane;
    local float Distance, Value;
    local GameRulesCache_VisibilityInfo Sight;
    local bool bPossible;

    if (Lanes.Find('EnemyID', Enemy.ObjectID) == INDEX_NONE)
        return false;
    if (`XWORLD.IsTileOutOfRange(Tile) || `XWORLD.IsTileOutOfRange(Enemy.TileLocation))
        return false;
    Distance = VSize(`XWORLD.GetPositionFromTileCoordinates(Enemy.TileLocation)
        - `XWORLD.GetPositionFromTileCoordinates(Tile));
    foreach Lanes(Lane)
    {
        if (Lane.EnemyID != Enemy.ObjectID || Distance < Lane.Minimum || Distance > Lane.Maximum
            || !AllowsTarget(Soldier, Lane.TargetMask))
            continue;
        if (!bPossible && !`XWORLD.CanSeeTileToTile(Enemy.TileLocation, Tile, Sight))
            return false;
        bPossible = true;
        Value = ControlValue(Defense, Lane.BindID > 0);
        if (Value > Bonus || (Value == Bonus && Lane.AbilityID < PullID))
        {
            Bonus = Value;
            PullID = Lane.AbilityID;
            BindID = Lane.BindID;
        }
    }
    return bPossible;
}

/** Return ordinary exposure plus separate evidence for the last tile. The
 * control premium is added after the health and directional risk caps.
 */
function float RiskAt(XComGameState_Unit Soldier, TTile Tile, const out array<StateObjectReference> Contacts)
{
    local StateObjectReference Ref;
    local XComGameState_Unit Enemy;
    local float Total, Worst, Risk;

    Bonus = 0.0;
    PullID = 0;
    BindID = 0;
    foreach Contacts(Ref)
    {
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
        if (!class'APX_CombatPlanner'.static.IsVisibleHostile(Soldier, Enemy, Contacts)
            || Enemy.bRemovedFromPlay
            || (!Threatens(Enemy, Soldier, Tile) && PullOnly.Find(Ref.ObjectID) != INDEX_NONE))
            continue;
        Risk = class'APX_MissionPlanner'.static.ThreatRiskAtTile(Soldier, Enemy, Tile);
        Total += Risk;
        Worst = FMax(Worst, Risk);
    }
    Risk = class'APX_MissionPlanner'.static.CombinedExposure(Total, Worst, 1.0);
    if (Bonus > 0.0)
        return FMax(6.0, Risk);
    return Risk;
}
