/** One decision's comparison of uncovered full-AP approaches. The ordinary
 * ranking already compared stationary actions and other soldiers. Only the
 * final winning move can request one shorter, independently checked path.
 */
class APX_ContactApproach extends Object
    dependson(X2GameRuleset);

// Only this decision may trade a red approach for the scout's own legal arm.
var private array<int> UnsupportedScouts;
// Native contact with a missing or incomplete team response.
var private array<int> PartialScouts;
// Two unengaged groups can justify staging even with a legal supporter.
var private array<int> MultipleScouts;
var private array<int> GapUnits;
var private array<TTile> GapEnds;
var private XComWorldData World;
var private int Rebuilds;
var private float OriginalScore;
var private string Gate;

var array<TTile> ShortPath;
var TTile ShortGoal;
var float ShortScore;
var string ShortEvidence;

/** Capture map identity alongside the controller's existing history frame. */
function Begin()
{
    World = `XWORLD;
    if (World != none)
        Rebuilds = World.NumRebuilds;
}

/** Never combine geometry across a map replacement or rebuild. */
function bool CurrentMap()
{
    return World != none && World == `XWORLD && World.NumRebuilds == Rebuilds;
}

/** Break close opening ties by preferring less likely extra contact while
 * keeping an uncertain field below a clear one. Only the surplus above
 * the ordinary floor is at risk. Urgent missions never enter this comparison.
 */
static function float OpeningFieldScore(float Score, int Band)
{
    if (Band == 0 || Score <= 2.0)
        return Score;
    if (Band == 2)
        return FMin(Score, FMax(2.01, Score - 4.0));
    return FMin(Score, FMax(2.01, Score - 2.0));
}

/** Store only the ID and endpoint of an uncovered, unpriced or multi-group approach. The squad ranking
 * still sees the normal candidate even beyond the six-entry review limit.
 */
function Observe(int UnitID, const out array<TTile> Path, int Gap)
{
    if ((Gap != 1 && Gap != 2 && Gap != 3 && Gap != 4) || UnitID <= 0 || GapUnits.Length >= 6 || Path.Length < 2 || Path.Length > 64
        || GapUnits.Find(UnitID) != INDEX_NONE)
        return;
    if (Gap >= 1 && Gap <= 3)
        PartialScouts.AddItem(UnitID);
    if (Gap == 3)
        UnsupportedScouts.AddItem(UnitID);
    if (Gap == 4)
        MultipleScouts.AddItem(UnitID);
    GapUnits.AddItem(UnitID);
    GapEnds.AddItem(Path[Path.Length - 1]);
}

/** Require an exact route match. A safe shorter route must never inherit
 * the original red route's decision to hold.
 */
static function bool SameRoute(const out array<TTile> Before, const out array<TTile> After)
{
    local int Index;

    if (Before.Length < 2 || Before.Length != After.Length)
        return false;
    for (Index = 0; Index < Before.Length; ++Index)
    {
        if (Before[Index] != After[Index])
            return false;
    }
    return true;
}

/** Defer a red crossing only after teammates moved and a paid primary
 * would be lost. A fresh turn with no progress must still consider entry.
 */
function bool NeedsFormation(int UnitID, int Band, int ProgressOrders)
{
    return ProgressOrders > 0 && Band == 2 && UnsupportedScouts.Find(UnitID) != INDEX_NONE;
}

/** An unresolved team response to a native LOS crossing can justify
 * one staging turn even on a yellow field. Forecast alone cannot.
 * The controller separately verifies urgency, stance, route and turn.
 */
function bool StageOpening(int UnitID, bool bMultiple, int NativeSlot)
{
    return bMultiple || (NativeSlot > 0 && PartialScouts.Find(UnitID) != INDEX_NONE);
}

/** A different soldier, a stationary action or an unrelated route cannot
 * inherit a shorter approach from this comparison.
 */
function bool Matches(int UnitID, const out array<TTile> Path)
{
    local int Index;

    Index = GapUnits.Find(UnitID);
    return Index != INDEX_NONE && Path.Length > 2 && Path.Length <= 64
        && Path[Path.Length - 1] == GapEnds[Index];
}

/** Sample at most three earlier tiles within the first half of the route.
 * The existing ranker requires positive progress, native blue cost, support,
 * endpoint safety and a current mission goal. Equal weights rank by gain.
 */
private function bool Rank(XComGameState_Unit Soldier, const out array<TTile> Path,
    TTile Goal, APX_RouteTempo Tempo, int Turn, APX_ExplosiveCoverKnowledge Snapshot,
    out TTile Destination)
{
    local int Steps, Index, Pick;
    local array<TTile> Tiles;
    local array<int> Weights;
    local float Gain;

    Steps = Min(6, (Path.Length - 1) / 2);
    for (Index = Steps; Index > 0 && Tiles.Length < 3; --Index)
    {
        Tiles.AddItem(Path[Index]);
        Weights.AddItem(1);
    }
    Pick = class'APX_MissionPlanner'.static.RankShortPreparationTile(
        Soldier, Tiles, Weights, Tempo, Turn, Gain, ShortGoal, Snapshot, Gate);
    if (Pick < 0 || Pick >= Tiles.Length)
        return false;
    Gate = "goal_changed";
    if (ShortGoal != Goal)
        return false;
    Destination = Tiles[Pick];
    ShortScore = class'APX_MissionPlanner'.static.ScoreOrdinaryRouteCandidate(Gain);
    Gate = "lower_gain";
    // Only a recorded gap can reach Rank. A verified supported blue
    // step may trade up to 40% of surplus progress to avoid that gap.
    return ShortScore > 2.0 && ShortScore - 2.0 >= 0.60 * (OriginalScore - 2.0);
}

/** Check the whole rebuilt path with the remaining shared budgets. Require
 * one blue action, a smaller step count, and a legal non-repeated endpoint.
 */
private function bool Build(APX_Controller Driver, XComGameState_Unit Soldier, TTile Destination,
    int MaxSteps, out int Concealment)
{
    local XGUnit Visualizer;

    if (!class'APX_MissionPlanner'.static.BuildShortPreparationPath(
        Soldier, Destination, MaxSteps, Concealment, ShortPath, Gate))
        return false;
    Gate = "blue_cost";
    Visualizer = XGUnit(Soldier.GetVisualizer());
    if (Visualizer == none || Visualizer.m_kReachableTilesCache == none
        || class'APX_MissionPlanner'.static.ReadDetonationPathAP(
            Visualizer.m_kReachableTilesCache, ShortPath, Visualizer.GetMobility(), 1) != 1)
        return false;
    Gate = "visited";
    return Driver.CanUseMove(Soldier, ShortPath);
}

/** Try only the selected ordinary approach, using one native reconstruction
 * and up to six entered tiles. A failed gate leaves all original outputs
 * in the controller intact. No contact or exposure budget is replenished.
 */
function bool TryShort(APX_Controller Driver, XComGameState_Unit Soldier, const out array<TTile> Path,
    float Score, TTile Goal, APX_RouteTempo Tempo, int Turn, APX_ExplosiveCoverKnowledge Snapshot,
    const out array<StateObjectReference> Units, const out array<StateObjectReference> Interactives,
    bool bComplete, string Reason, int HistoryIndex, out int Checks, out int Tiles, out int LOS,
    out int CoverChecks, out int Concealment)
{
    local TTile Destination;
    local int Limit;

    OriginalScore = Score;
    Gate = "context";
    if (!CurrentMap() || !Driver.IsCurrentAidDecision(HistoryIndex) || !bComplete
        || !Matches(Soldier.ObjectID, Path) || Soldier.IsConcealed() || !Soldier.IsAbleToAct()
        || Driver.HasAmbushStationaryHazard(Soldier) || !class'APX_MissionPlanner'.static.HasLegalMove(Soldier)
        || class'APX_MissionPlanner'.static.HasActiveMissionDeadline()
        || class'APX_MissionPlanner'.static.HasBleedingSquadmate(Soldier)
        || class'APX_MissionPlanner'.static.ShouldEvacuate(Soldier))
        return false;
    Limit = Min(6, Min(Path.Length - 2, Min(Tiles, CoverChecks)));
    Gate = "budget";
    if (Limit <= 0 || Checks <= 0 || LOS <= 0)
        return false;
    if (!Rank(Soldier, Path, Goal, Tempo, Turn, Snapshot, Destination)
        || !Build(Driver, Soldier, Destination, Limit, Concealment))
        return false;
    if (!class'APX_MissionPlanner'.static.TryFinishBudgetPreparation(
        Soldier, ShortPath, Units, Interactives, bComplete, Reason, HistoryIndex,
        Checks, Tiles, LOS, CoverChecks, ShortEvidence, Gate, Snapshot))
        return false;
    Gate = "stale";
    if (!CurrentMap() || !Driver.IsCurrentAidDecision(HistoryIndex))
        return false;
    Gate = "shorter";
    return true;
}

/** Preserve the approved native action's target, including any secondary
 * list. A changed slot requires fresh planning. Never synthesize a target.
 */
private static function bool SameSlot(const out AvailableAction Before,
    const out AvailableAction Now, int Slot)
{
    local int Index;

    if (Before.bFreeAim != Now.bFreeAim || Before.AvailableTargets.Length != Now.AvailableTargets.Length)
        return false;
    if (Slot == INDEX_NONE)
        return Now.AvailableTargets.Length == 0;
    if (Slot < 0 || Slot >= Now.AvailableTargets.Length
        || Now.AvailableTargets[Slot].PrimaryTarget.ObjectID != Before.AvailableTargets[Slot].PrimaryTarget.ObjectID
        || Now.AvailableTargets[Slot].AdditionalTargets.Length > 64
        || Now.AvailableTargets[Slot].AdditionalTargets.Length != Before.AvailableTargets[Slot].AdditionalTargets.Length)
        return false;
    for (Index = 0; Index < Now.AvailableTargets[Slot].AdditionalTargets.Length; ++Index)
    {
        if (Now.AvailableTargets[Slot].AdditionalTargets[Index].ObjectID
            != Before.AvailableTargets[Slot].AdditionalTargets[Index].ObjectID)
            return false;
    }
    return true;
}

/** Trigger a fresh order check even with no compared movement. Inspect
 * the planned target in the original frame so a later change cannot
 * silently remove this guard. A name alone never awards rescue points.
 */
function bool TargetsBind(const out AvailableAction Action, int Slot, int HistoryIndex)
{
    local XComGameState_Unit TargetUnit;
    local int TargetID;

    if (Slot < 0 || Slot >= Action.AvailableTargets.Length || HistoryIndex < 0 || `XCOMHISTORY == none)
        return false;
    TargetID = Action.AvailableTargets[Slot].PrimaryTarget.ObjectID;
    if (TargetID <= 0)
        return false;
    TargetUnit = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(TargetID,, HistoryIndex));
    return TargetUnit != none && TargetUnit.AppliedEffectNames.Find(
        class'X2Ability_Viper'.default.BindSustainedEffectName) != INDEX_NONE;
}

/** Bounded final read for the winning contact order only. Recheck the
 * actual player, owner, native success and repeat budget in the same frame.
 */
function bool Ready(APX_Controller Driver, int PlayerID, int HistoryIndex, XComGameState_Unit Soldier,
    bool bMove, const out array<TTile> Path, const out AvailableAction Action, int Slot)
{
    local GameRulesCache_Unit Cache;
    local AvailableAction Candidate;
    local XComGameState_Ability Ability;
    local StateObjectReference ID;
    local bool bFound;

    if (!CurrentMap() || !Driver.IsCurrentAidDecision(HistoryIndex) || `TACTICALRULES == none
        || !class'APX_SquadPlanner'.static.IsLocalSoldier(Soldier, PlayerID) || !Soldier.IsAbleToAct()
        || Soldier.bRemoved || `XCOMHISTORY.GetGameStateForObjectID(Soldier.ObjectID) != Soldier
        || !`TACTICALRULES.GetGameRulesCache_Unit(Soldier.GetReference(), Cache)
        || Cache.UnitObjectRef.ObjectID != Soldier.ObjectID || Cache.LastUpdateHistoryIndex != HistoryIndex
        || Cache.AvailableActions.Length > 512)
        return false;
    ID = Action.AbilityObjectRef;
    if (bMove)
    {
        if (Path.Length < 2 || Path[0] != Soldier.TileLocation || !Driver.CanUseMove(Soldier, Path))
            return false;
        ID = Soldier.FindAbility('StandardMove');
    }
    if (ID.ObjectID <= 0)
        return false;
    Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(ID.ObjectID));
    if (Ability == none || Ability.bRemoved || Ability.ObjectID != ID.ObjectID
        || Ability.OwnerStateObject.ObjectID != Soldier.ObjectID)
        return false;
    foreach Cache.AvailableActions(Candidate)
    {
        if (Candidate.AbilityObjectRef.ObjectID != ID.ObjectID)
            continue;
        if (bFound || Candidate.AvailableCode != 'AA_Success' || !Candidate.bInputTriggered
            || (!bMove && (!SameSlot(Action, Candidate, Slot) || !Driver.CanUseAction(Soldier, Candidate, Slot))))
            return false;
        bFound = true;
    }
    return bFound && CurrentMap() && Driver.IsCurrentAidDecision(HistoryIndex);
}

/** True when at least one approach warranted a staging comparison. */
function bool HasGap()
{
    return GapUnits.Length > 0;
}

/** One bounded record, independent of the action receipt and actual result. */
function string Describe(int SelectedID, bool bMove, float Score)
{
    local string Detail;
    local int UnitID;

    Detail = "unit=" $ SelectedID @ "move=" $ string(bMove) @ "score=" $ Score;
    foreach GapUnits(UnitID)
    {
        if (MultipleScouts.Find(UnitID) != INDEX_NONE)
            Detail = Detail @ "multi_entry=" $ UnitID;
        else
            Detail = Detail @ "uncovered=" $ UnitID;
    }
    if (Gate != "")
        Detail = Detail @ "gate=" $ Gate @ "original=" $ OriginalScore @ "short=" $ ShortScore;
    return Detail;
}
