/** Compare a winning Aid Protocol with the recipient's already assessed blue move.
 * This object lives for one squad decision. It cannot issue or reserve an order.
 */
class APX_AidTiming extends Object;

/** A mission route which passed the normal movement and controller checks. */
struct AidRoute
{
    var int UnitID;
    var array<TTile> Path;
    var float Score;
    var string Evidence;
};

var array<AidRoute> Routes;
var array<StateObjectReference> Contacts;
var array<int> PossibleReactions;
var int RemainingPairs;
var int OtherIndex, OtherID, CooldownTurns, DefenseBonus, PointCost, UnknownMobility, PossibleCover;
var float OtherValue, OriginRisk, EndRisk, TransitRisk, ProjectedValue;
var string OtherBasis, Reaction, Reason;

/** Keep only a current, bounded proposal. A missing proposal says nothing about mobility. */
function RememberMove(XComGameState_Unit Soldier, const out array<TTile> Path, float Score, string Evidence)
{
    local AidRoute Route;

    if (Soldier == none || Score <= 2.0 || Path.Length < 2 || Path.Length > 32
        || Path[0] != Soldier.TileLocation || Path[Path.Length - 1] == Path[0]
        || Routes.Length >= 16 || Routes.Find('UnitID', Soldier.ObjectID) != INDEX_NONE)
        return;
    Route.UnitID = Soldier.ObjectID;
    Route.Path = Path;
    Route.Score = Score;
    Route.Evidence = Evidence;
    Routes.AddItem(Route);
}

/** Copy a retained normal combat route for another comparison in this
 * decision. The caller must recheck the native move and its safety.
 */
function bool ReadRetainedMove(int UnitID, out array<TTile> Path, out float Score)
{
    local int Index;

    Path.Length = 0;
    Score = 0.0;
    Index = Routes.Find('UnitID', UnitID);
    if (Index == INDEX_NONE)
        return false;
    Path = Routes[Index].Path;
    Score = Routes[Index].Score;
    return true;
}

/** Return 2 for a possible aimed reaction, 1 for ordinary aim, 0 for only
 * known bypass attacks, -1 for incomplete or custom mechanics. Never query
 * hostile costs, readiness, or the attack the AI intends to use.
 */
static function int DefenseMode(XComGameState_Unit Enemy)
{
    local StateObjectReference Ref;
    local XComGameState_Ability Ability;
    local X2AbilityTemplate Template;
    local X2AbilityToHitCalc_StandardAim Aim;
    local bool bAttack, bAimed, bUnknown;

    if (Enemy.Abilities.Length > 128)
        return -1;
    foreach Enemy.Abilities(Ref)
    {
        Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
        if (Ability == none || Ability.bRemoved || Ability.OwnerStateObject.ObjectID != Enemy.ObjectID
            || Ability.GetMyTemplate() == none)
        {
            bUnknown = true;
            continue;
        }
        Template = Ability.GetMyTemplate();
        if (Template.bIsPassive || Template.Hostility != eHostility_Offensive)
            continue;
        bAttack = true;
        if (Template.AbilityToHitCalc != none && Template.AbilityToHitCalc.Class == class'X2AbilityToHitCalc_DeadEye')
            continue;
        Aim = X2AbilityToHitCalc_StandardAim(Template.AbilityToHitCalc);
        if (Aim == none || Aim.Class != class'X2AbilityToHitCalc_StandardAim')
        {
            bUnknown = true;
            continue;
        }
        if (Aim.bGuaranteedHit || Aim.bIndirectFire || Aim.bMultiTargetOnly)
            continue;
        if (Aim.bReactionFire)
            return 2;
        bAimed = true;
    }
    if (bUnknown || !bAttack)
        return -1;
    if (bAimed)
        return 1;
    return 0;
}

/** Preserve uncertain threats, but remove known defense-independent attacks
 * from Aid scoring. Only the original visible contacts qualify.
 */
static function ReadContacts(XComGameState_Unit SourceUnit, const out array<StateObjectReference> VisibleEnemies,
    out array<StateObjectReference> Relevant, out array<int> Reactions)
{
    local StateObjectReference Ref;
    local XComGameState_Unit Enemy;
    local int Mode;

    Relevant.Length = 0;
    Reactions.Length = 0;
    if (VisibleEnemies.Length > 16 || SourceUnit.HasSoldierAbility('ThreatAssessment'))
    {
        Relevant = VisibleEnemies;
        return;
    }
    foreach VisibleEnemies(Ref)
    {
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
        if (!class'APX_CombatPlanner'.static.IsVisibleHostile(SourceUnit, Enemy, VisibleEnemies)
            || Enemy.IsMeleeOnly() || Enemy.bRemovedFromPlay)
            continue;
        Mode = DefenseMode(Enemy);
        if (Mode != 0)
            Relevant.AddItem(Ref);
        if (Mode == 2 || Mode < 0)
            Reactions.AddItem(Ref.ObjectID);
    }
}

/** Look back only to our preceding turn end. A visible arming after that
 * boundary is evidence of danger, never proof of a remaining enemy point.
 * A subsequent visible shot, gap or truncated window leaves readiness unknown.
 */
static function bool SawArm(int PlayerID, int HistoryIndex, const out array<int> Lanes)
{
    local XComGameState Frame;
    local XComGameStateContext_Ability Context;
    local XComGameStateContext_TacticalGameRule Rule;
    local array<StateObjectReference> Before;
    local array<int> Seen;
    local int Cursor, SourceID, Arm, Shot;
    local bool bObserved;

    for (Cursor = HistoryIndex; Cursor > 0 && Cursor > HistoryIndex - 256; --Cursor)
    {
        Frame = `XCOMHISTORY.GetGameStateFromHistory(Cursor);
        if (Frame == none)
            return false;
        Rule = XComGameStateContext_TacticalGameRule(Frame.GetContext());
        if (Rule != none && Rule.PlayerRef.ObjectID == PlayerID && Rule.GameRuleType == eGameRule_PlayerTurnEnd)
            return bObserved;
        Context = XComGameStateContext_Ability(Frame.GetContext());
        if (Context == none || Context.InterruptionStatus == eInterruptionStatus_Interrupt)
            continue;
        SourceID = Context.InputContext.SourceObject.ObjectID;
        if (Lanes.Find(SourceID) == INDEX_NONE || Seen.Find(SourceID) != INDEX_NONE)
            continue;
        Arm = class'APX_RoutineOverwatchEvidence'.static.ArmFamily(Context.InputContext.AbilityTemplateName);
        Shot = class'APX_RoutineOverwatchEvidence'.static.ReactionFamily(Context.InputContext.AbilityTemplateName);
        if (Arm == 0 && Shot == 0)
            continue;
        Before.Length = 0;
        class'X2TacticalVisibilityHelpers'.static.GetAllVisibleEnemiesForPlayer(PlayerID, Before, Cursor - 1);
        if (Before.Find('ObjectID', SourceID) == INDEX_NONE)
            continue;
        Seen.AddItem(SourceID);
        if (Arm > 0 && Context.ResultContext.HitResult == eHit_Success)
            bObserved = true;
    }
    return false;
}

/** Require the installed persistent defense, positive bonus and supported AP
 * projection. Additional covering fire has independent value, so retain that
 * order. A moving specialist must be able to pay in either order.
 */
function bool CanWait(XComGameState_Unit SourceUnit, XComGameState_Unit Mover, XComGameState_Ability Ability)
{
    local X2AbilityTemplate Template;
    local X2Effect Effect;
    local X2Effect_AidProtocol Buff;
    local XComGameState_Item Item;
    local X2GremlinTemplate Gremlin;
    local array<name> Points;
    local bool bPersistent;

    Template = Ability.GetMyTemplate();
    if (Template == none || Template.AbilityCooldown == none
        || Template.AbilityCooldown.Class != class'X2AbilityCooldown_AidProtocol'
        || Template.AbilityTargetEffects.Length > 16 || Template.AbilityTargetStyle == none
        || Template.AbilityTargetStyle.Class != class'X2AbilityTarget_Single'
        || Template.AbilityCosts.Length != 1)
        return false;
    CooldownTurns = Template.AbilityCooldown.iNumTurns;
    if (SourceUnit.HasSoldierAbility('ThreatAssessment'))
    {
        ++CooldownTurns;
        Reason = "additional_covering_fire";
        return false;
    }
    foreach Template.AbilityTargetEffects(Effect)
    {
        Buff = X2Effect_AidProtocol(Effect);
        if (Buff != none && Buff.Class == class'X2Effect_AidProtocol' && Buff.EffectName == 'AidProtocol'
            && Buff.iNumTurns == 1 && !Buff.bInfiniteDuration && !Buff.bCanTickEveryAction
            && !Buff.bRemoveWhenTargetConcealmentBroken && Buff.WatchRule == eGameRule_PlayerTurnBegin)
            bPersistent = true;
    }
    DefenseBonus = class'X2Effect_AidProtocol'.default.BASE_DEFENSE;
    Item = Ability.GetSourceWeapon();
    if (Item != none)
    {
        Gremlin = X2GremlinTemplate(Item.GetMyTemplate());
        if (Gremlin != none)
            DefenseBonus += Gremlin.AidProtocolBonus;
    }
    if (!bPersistent || CooldownTurns <= 0 || DefenseBonus <= 0
        || !class'APX_ActionEconomy'.static.ProjectAfterAction(Ability, SourceUnit, Points))
        return false;
    PointCost = SourceUnit.ActionPoints.Length - Points.Length;
    if (PointCost != 1)
        return false;
    if (Mover != SourceUnit)
        return true;
    return Points.Find(class'X2CharacterTemplateManager'.default.StandardActionPoint) != INDEX_NONE
        && class'APX_MissionPlanner'.static.ActionPointsAfterBlueMove(Mover, Points)
        && class'APX_MissionPlanner'.static.CanAttackWithActionPoints(Ability, SourceUnit, Points);
}

/** Confirm one normal movement point, current cache origin and path costs. */
static function bool IsBlue(XComGameState_Unit Mover, const out array<TTile> Path)
{
    local XGUnit Visualizer;
    local X2ReachableTilesCache Cache;
    local TTile Origin;
    local float MaxCost;

    if (Path.Length < 2 || Path[0] != Mover.TileLocation || !Mover.IsAbleToAct() || Mover.NumActionPointsForMoving() <= 0
        || !class'APX_MissionPlanner'.static.HasLegalMove(Mover))
        return false;
    Visualizer = XGUnit(Mover.GetVisualizer());
    if (Visualizer == none || Visualizer.m_kReachableTilesCache == none)
        return false;
    Cache = Visualizer.m_kReachableTilesCache;
    Cache.UpdateTileCacheIfNeeded();
    Cache.GetCacheOriginAndMaxCost(Origin, MaxCost);
    return Origin == Mover.TileLocation && MaxCost > 0.0 && Visualizer.GetMobility() > 0.0
        && Cache.IsTileReachable(Path[Path.Length - 1])
        && class'APX_MissionPlanner'.static.ReadDetonationPathAP(Cache, Path, Visualizer.GetMobility(), 1) == 1;
}

/** Use the same directional risk scale as ScoreSupport, without a second health multiplier. */
function float RiskAt(XComGameState_Unit Soldier, TTile Tile)
{
    local StateObjectReference Ref;
    local XComGameState_Unit Enemy;
    local float Total, Worst, Risk;

    foreach Contacts(Ref)
    {
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
        Risk = class'APX_MissionPlanner'.static.ThreatRiskAtTile(Soldier, Enemy, Tile);
        Total += Risk;
        Worst = FMax(Worst, Risk);
    }
    return class'APX_MissionPlanner'.static.CombinedExposure(Total, Worst, 1.0);
}

/** Estimate potential movement fire from visible lines along every step,
 * including arrival. Origin exposure alone cannot establish a reaction.
 */
function ReadRoute(XComGameState_Unit Mover, const out array<TTile> Path, int HistoryIndex)
{
    local array<int> Lanes;
    local int EnemyID, Step;
    local XComGameState_Unit Enemy;
    local TTile EnemyTile, StepTile;
    local GameRulesCache_VisibilityInfo Visibility;
    local float Risk, Total, Worst;

    OriginRisk = RiskAt(Mover, Mover.TileLocation);
    EndRisk = RiskAt(Mover, Path[Path.Length - 1]);
    Reaction = "no_aimed_lane";
    for (Step = 1; Step < Path.Length; ++Step)
    {
        StepTile = Path[Step];
        Total = 0.0;
        Worst = 0.0;
        foreach PossibleReactions(EnemyID)
        {
            Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(EnemyID));
            EnemyTile = Enemy.TileLocation;
            if (!`XWORLD.CanSeeTileToTile(EnemyTile, StepTile, Visibility))
                continue;
            if (Lanes.Find(EnemyID) == INDEX_NONE)
                Lanes.AddItem(EnemyID);
            Risk = class'APX_MissionPlanner'.static.ThreatRiskAtTile(Mover, Enemy, StepTile);
            Total += Risk;
            Worst = FMax(Worst, Risk);
        }
        TransitRisk = FMax(TransitRisk, class'APX_MissionPlanner'.static.CombinedExposure(Total, Worst, 1.0));
    }
    if (Lanes.Length > 0)
    {
        Reaction = "unknown";
        if (SawArm(Mover.GetAssociatedPlayerID(), HistoryIndex, Lanes))
            Reaction = "observed_arm";
    }
}

/** A rejected native StandardMove is stronger evidence than a missing proposal.
 * Absent or incomplete cache entries cannot establish a movement block.
 */
static function bool MoveRejected(XComGameState_Unit Soldier)
{
    local StateObjectReference MoveRef;
    local GameRulesCache_Unit UnitCache;
    local AvailableAction Candidate;

    MoveRef = Soldier.FindAbility('StandardMove');
    if (MoveRef.ObjectID == 0 || !`TACTICALRULES.GetGameRulesCache_Unit(Soldier.GetReference(), UnitCache))
        return false;
    foreach UnitCache.AvailableActions(Candidate)
    {
        if (Candidate.AbilityObjectRef.ObjectID == MoveRef.ObjectID && Candidate.bInputTriggered)
            return Candidate.AvailableCode != '' && Candidate.AvailableCode != 'AA_Success';
    }
    return false;
}

/** Estimate residual exposure for another friendly target. A full cached
 * movement envelope gives a conservative lower bound even where some paths
 * are unsafe. Never infer immobility from a missing or truncated route.
 */
function float RemainingRisk(XComGameState_Unit Soldier, out string Basis)
{
    local XGUnit Visualizer;
    local X2ReachableTilesCache Cache;
    local array<TTile> Tiles;
    local TTile Origin, Tile;
    local float Risk, MaxCost;
    local int Index;

    Risk = RiskAt(Soldier, Soldier.TileLocation);
    if (!Soldier.IsAbleToAct() || Soldier.NumActionPointsForMoving() <= 0)
    {
        Basis = "no_move_points";
        return Risk;
    }
    Basis = "mobility_unknown";
    Index = Routes.Find('UnitID', Soldier.ObjectID);
    if (Index == INDEX_NONE && MoveRejected(Soldier))
    {
        Basis = "standard_move_blocked";
        return Risk;
    }
    if (Index != INDEX_NONE)
    {
        Tile = Routes[Index].Path[Routes[Index].Path.Length - 1];
        Risk = FMin(Risk, RiskAt(Soldier, Tile));
        Basis = "planned_endpoint";
        if (Risk < 6.0)
            return Risk;
    }
    Visualizer = XGUnit(Soldier.GetVisualizer());
    if (Visualizer == none || Visualizer.m_kReachableTilesCache == none)
        return -1.0;
    Cache = Visualizer.m_kReachableTilesCache;
    Cache.UpdateTileCacheIfNeeded();
    Cache.GetCacheOriginAndMaxCost(Origin, MaxCost);
    if (Origin != Soldier.TileLocation || MaxCost <= 0.0)
        return -1.0;
    Cache.GetAllPathableTiles(Tiles, MaxCost, false);
    if (Tiles.Length == 0 || Tiles.Length > 256 || Tiles.Length * Contacts.Length > RemainingPairs)
        return -1.0;
    foreach Tiles(Tile)
    {
        if (`XWORLD.IsTileOutOfRange(Tile))
            return -1.0;
        RemainingPairs -= Contacts.Length;
        Risk = FMin(Risk, RiskAt(Soldier, Tile));
        if (Risk < 6.0)
        {
            Basis = "possible_cover";
            return Risk;
        }
    }
    Basis = "all_cached_exposed";
    return Risk;
}

/** Spend bounded cache checks in descending order of current support value.
 * The current position bounds the residual risk from above. Break ties by
 * object ID and preserve the original native target indices for dispatch.
 */
function OrderAlternatives(XComGameState_Unit SourceUnit, AvailableAction Action, int TargetIndex,
    out array<int> Ordered)
{
    local XComGameState_Unit Soldier;
    local array<float> Values;
    local int Index, Rank, Earlier;

    Ordered.Length = 0;
    Values.Length = Action.AvailableTargets.Length;
    for (Index = 0; Index < Action.AvailableTargets.Length; ++Index)
    {
        if (Index == TargetIndex)
            continue;
        Soldier = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(
            Action.AvailableTargets[Index].PrimaryTarget.ObjectID));
        if (Soldier == none || Soldier.GetAssociatedPlayerID() != SourceUnit.GetAssociatedPlayerID())
            continue;
        Values[Index] = class'APX_CombatPlanner'.static.ScoreSupport(SourceUnit, Soldier, 'AidProtocol', Contacts);
        if (Values[Index] <= 0.0)
            continue;
        for (Rank = 0; Rank < Ordered.Length; ++Rank)
        {
            Earlier = Ordered[Rank];
            if (Values[Index] > Values[Earlier] || (Values[Index] == Values[Earlier]
                && Soldier.ObjectID < Action.AvailableTargets[Earlier].PrimaryTarget.ObjectID))
                break;
        }
        Ordered.InsertItem(Rank, Index);
    }
}

/** Rank only other native targets after discounting their own potential
 * escape. A theoretical safe tile never becomes an order from this search.
 */
function FindOther(XComGameState_Unit SourceUnit, AvailableAction Action, int TargetIndex)
{
    local XComGameState_Unit Soldier;
    local array<int> Ordered;
    local int Index;
    local float Risk, Health, Value;
    local string Basis;

    OtherIndex = INDEX_NONE;
    OtherBasis = "no_supported_alternative";
    RemainingPairs = 384;
    OrderAlternatives(SourceUnit, Action, TargetIndex, Ordered);
    foreach Ordered(Index)
    {
        Soldier = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(
            Action.AvailableTargets[Index].PrimaryTarget.ObjectID));
        if (Soldier == none)
            continue;
        Risk = RemainingRisk(Soldier, Basis);
        if (Risk < 0.0)
        {
            ++UnknownMobility;
            continue;
        }
        if (Risk < 6.0)
        {
            ++PossibleCover;
            continue;
        }
        Health = Soldier.GetCurrentStat(eStat_HP) / FMax(1.0, Soldier.GetMaxStat(eStat_HP));
        Value = class'APX_CombatPlanner'.static.ScoreAidDefense(Health, Risk, Contacts.Length);
        if (Value > OtherValue || (Value == OtherValue && Soldier.ObjectID < OtherID))
        {
            OtherIndex = Index;
            OtherValue = Value;
            OtherID = Soldier.ObjectID;
            OtherBasis = Basis;
        }
    }
}

/** Return 0 to keep Aid, 1 to move and reassess, 2 to redirect the same
 * cast. A possible shot needs a larger reduction and healthy traveler.
 * Preserve the order when the endpoint itself still merits protection.
 */
function int SelectOrder(float Health, float MoveScore, float PostValue)
{
    local float Margin;

    Reason = "exposed_endpoint";
    if (Reaction == "observed_arm")
    {
        Reason = "protect_transit";
        return 0;
    }
    if (Reaction == "unknown" && (Health <= 0.5 || TransitRisk > OriginRisk
        || EndRisk > OriginRisk * 0.5))
    {
        Reason = "uncertain_transit";
        return 0;
    }
    if (OriginRisk <= 0.0 || EndRisk > OriginRisk * 0.75)
        return 0;
    Margin = 2.0 + FMin(4.0, float(CooldownTurns));
    if (OtherIndex != INDEX_NONE && OtherValue > FMax(0.0, PostValue) + Margin)
    {
        Reason = "other_remains_exposed";
        return 2;
    }
    if (PostValue > 0.0)
        return 0;
    if (MoveScore + Margin < 0.5
        * class'APX_CombatPlanner'.static.ScoreAidDefense(Health, OriginRisk, Contacts.Length))
    {
        Reason = "weak_move";
        return 0;
    }
    Reason = "move_then_recheck";
    return 1;
}

/** Compare a single winning native cast. No movement or follow-up is booked.
 * Leave a specialist's own retained attack intact when moving could lose it.
 */
function int Compare(XComGameState_Unit SourceUnit, XComGameState_Unit Mover, XComGameState_Ability Ability,
    AvailableAction Action, int TargetIndex, float BestScore, int HistoryIndex,
    const out array<StateObjectReference> VisibleEnemies, out array<TTile> ProposedPath,
    out float ProposedScore, out string ProposedEvidence)
{
    local float Health;
    local int RouteIndex, Choice, AttackID, AttackTargetID;
    local float AttackValue;
    local array<TTile> CandidatePath;

    RouteIndex = Routes.Find('UnitID', Mover.ObjectID);
    if (RouteIndex == INDEX_NONE)
        return 0;
    // Both const out readers need a local array. Only export it if movement wins.
    CandidatePath = Routes[RouteIndex].Path;
    Reason = "unsupported_order";
    Reaction = "unchecked";
    OtherBasis = "unchecked";
    if (VisibleEnemies.Length > 16 || Action.AvailableTargets.Length > 16
        || !IsBlue(Mover, CandidatePath) || !CanWait(SourceUnit, Mover, Ability)
        || class'APX_ActionEconomy'.static.HasVisibleRulerReaction(SourceUnit, VisibleEnemies))
        return 0;
    ReadContacts(SourceUnit, VisibleEnemies, Contacts, PossibleReactions);
    if (Contacts.Length == 0)
        return 0;
    if (Mover == SourceUnit
        && BestScore > class'APX_CombatPlanner'.static.ScoreSupport(SourceUnit, Mover, 'AidProtocol', Contacts))
    {
        Reason = "preserve_attack";
        return 0;
    }
    ReadRoute(Mover, CandidatePath, HistoryIndex);
    FindOther(SourceUnit, Action, TargetIndex);
    Health = Mover.GetCurrentStat(eStat_HP) / FMax(1.0, Mover.GetMaxStat(eStat_HP));
    ProjectedValue = FMax(0.0, class'APX_CombatPlanner'.static.ScoreAidDefense(Health, EndRisk, Contacts.Length));
    Choice = SelectOrder(Health, Routes[RouteIndex].Score, ProjectedValue);
    if (Choice == 1)
    {
        ProposedPath = CandidatePath;
        ProposedScore = Routes[RouteIndex].Score;
        ProposedEvidence = Routes[RouteIndex].Evidence;
    }
    if (Choice == 2)
        ProposedScore = class'APX_ActionEconomy'.static.ScoreWithRetainedAttack(SourceUnit, Ability,
            OtherValue, VisibleEnemies, AttackID, AttackTargetID, AttackValue);
    return Choice;
}

/** Explain the comparison, separately from the controller's actual dispatch. */
function string Describe(int SourceID, int MoverID, int Choice)
{
    return "source=" $ SourceID @ "recipient=" $ MoverID @ "reason=" $ Reason
        @ "order=" $ Choice @ "reaction=" $ Reaction @ "origin_risk=" $ OriginRisk
        @ "transit_risk=" $ TransitRisk @ "end_risk=" $ EndRisk
        @ "post_value=" $ ProjectedValue @ "other_unknown=" $ UnknownMobility @ "possible_cover=" $ PossibleCover
        @ "other=" $ OtherID @ "other_basis=" $ OtherBasis @ "other_value=" $ OtherValue
        @ "ap_cost=" $ PointCost @ "cooldown=" $ CooldownTurns @ "defense=" $ DefenseBonus
        @ "future_order=unverified";
}
