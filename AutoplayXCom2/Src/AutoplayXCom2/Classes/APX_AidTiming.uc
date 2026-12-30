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
var APX_AidExposure Exposure, SharedPulls;
var float OriginControl, EndControl, OtherControl, OriginGun, EndGun;
var int OriginPullID, OriginBindID, OtherPullID, OtherBindID;
var int EndPullID, EndBindID;
var name OriginLanding, EndLanding, OtherLanding;
var bool bRouteCompared;
/** Distinct potential shooters on the route. SawArm proves at most that one was seen arming. */
var int ReactionLanes;
// This object belongs to one committed decision. No shot or target is queued.
var APX_Controller Driver;
var XComGameState_Unit Caster;
var int CastID, CastSlot, TravelerID;
var int AttackID, AttackTargetID, AfterCast, AfterShot;
// Same confirmed ranged focus used for the initial action comparison.
var int StationaryFocusID;
var float AttackValue;
var bool bCastBlocksMove, bShotBlocksMove;
var private array<name> CastPoints;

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

/** Classify a single offensive template by the effect of target defense.
 * Unknown rolls stay distinct from verified bypasses and direct aim.
 */
static function int AimMode(X2AbilityTemplate Template)
{
    local X2AbilityToHitCalc_StandardAim Aim;

    if (Template == none)
        return -1;
    if (Template.bIsPassive || Template.Hostility != eHostility_Offensive
        || (Template.AbilityToHitCalc != none && Template.AbilityToHitCalc.Class == class'X2AbilityToHitCalc_DeadEye'))
        return 0;
    Aim = X2AbilityToHitCalc_StandardAim(Template.AbilityToHitCalc);
    if (Aim == none || Aim.Class != class'X2AbilityToHitCalc_StandardAim')
        return -1;
    if (Aim.bGuaranteedHit || Aim.bIndirectFire || Aim.bMultiTargetOnly)
        return 0;
    if (Aim.bReactionFire)
        return 2;
    return 1;
}

/** Return 2 for a possible aimed reaction, 1 for ordinary aim, 0 for only
 * known bypass attacks, -1 for incomplete or custom mechanics and -2
 * for a known aimed attack alongside an unknown roll. Never query
 * hostile costs, readiness, or the attack the AI intends to use.
 */
static function int DefenseMode(XComGameState_Unit Enemy)
{
    local StateObjectReference Ref;
    local XComGameState_Ability Ability;
    local X2AbilityTemplate Template;
    local int Mode;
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
        Mode = AimMode(Template);
        if (Mode == 2)
            return 2;
        if (Mode == 1)
            bAimed = true;
        if (Mode < 0)
            bUnknown = true;
    }
    if (bUnknown && bAimed)
        return -2;
    if (bUnknown || !bAttack)
        return -1;
    if (bAimed)
        return 1;
    return 0;
}

/** Count each visible hostile with confirmed direct aim once. An unknown
 * roll cannot earn defense points or certify safe movement. INDEX_NONE in
 * the reaction list blocks the optional reordering for this observation.
 */
static function ReadContacts(XComGameState_Unit SourceUnit, const out array<StateObjectReference> VisibleEnemies,
    out array<StateObjectReference> Relevant, out array<int> Reactions)
{
    local StateObjectReference Ref;
    local XComGameState_Unit Enemy;
    local int Mode;

    Relevant.Length = 0;
    Reactions.Length = 0;
    if (VisibleEnemies.Length > 16)
    {
        Reactions.AddItem(INDEX_NONE);
        return;
    }
    foreach VisibleEnemies(Ref)
    {
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
        if (Enemy == none || Enemy.ObjectID != Ref.ObjectID)
        {
            Reactions.AddItem(INDEX_NONE);
            continue;
        }
        if (!class'APX_CombatPlanner'.static.IsVisibleHostile(SourceUnit, Enemy, VisibleEnemies)
            || Enemy.IsMeleeOnly() || Enemy.bRemovedFromPlay || Relevant.Find('ObjectID', Ref.ObjectID) != INDEX_NONE)
            continue;
        Mode = DefenseMode(Enemy);
        if (Mode > 0 || Mode == -2)
            Relevant.AddItem(Ref);
        if (Mode < 0)
            Reactions.AddItem(INDEX_NONE);
        if (Mode == 2)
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

/** Return the installed one-turn defense in stat points. A different buff
 * or missing duration contract cannot receive a pull prevention bonus.
 */
static function int InstalledDefense(XComGameState_Ability Ability)
{
    local X2AbilityTemplate Template;
    local X2Effect Effect;
    local X2Effect_AidProtocol Buff;
    local XComGameState_Item Item;
    local X2GremlinTemplate Gremlin;
    local int Bonus;
    local bool bPersistent;

    Template = Ability.GetMyTemplate();
    if (Template == none || Template.AbilityTargetEffects.Length > 16)
        return 0;
    foreach Template.AbilityTargetEffects(Effect)
    {
        Buff = X2Effect_AidProtocol(Effect);
        if (Buff != none && Buff.Class == class'X2Effect_AidProtocol' && Buff.EffectName == 'AidProtocol'
            && Buff.iNumTurns == 1 && !Buff.bInfiniteDuration && !Buff.bCanTickEveryAction
            && !Buff.bRemoveWhenTargetConcealmentBroken && Buff.WatchRule == eGameRule_PlayerTurnBegin)
            bPersistent = true;
    }
    if (!bPersistent)
        return 0;
    Bonus = class'X2Effect_AidProtocol'.default.BASE_DEFENSE;
    Item = Ability.GetSourceWeapon();
    if (Item != none)
    {
        Gremlin = X2GremlinTemplate(Item.GetMyTemplate());
        if (Gremlin != none)
            Bonus += Gremlin.AidProtocolBonus;
    }
    return Bonus;
}

/** Return true only if the projected pool is empty or the verified
 * StandardMove cost rejects every remaining point. Missing movement
 * metadata is never proof that the specialist cannot move.
 */
static function bool NoMovePoints(XComGameState_Unit Soldier, const out array<name> Points)
{
    local StateObjectReference MoveRef;
    local XComGameState_Ability Move;
    local X2AbilityTemplate Template;
    local X2AbilityCost_ActionPoints Cost;

    if (Points.Length == 0)
        return true;
    if (Points.Length > 16 || Points.Find(class'X2CharacterTemplateManager'.default.StandardActionPoint) != INDEX_NONE)
        return false;
    MoveRef = Soldier.FindAbility('StandardMove');
    if (MoveRef.ObjectID <= 0)
        return false;
    Move = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(MoveRef.ObjectID));
    if (Move == none || Move.bRemoved || Move.ObjectID != MoveRef.ObjectID
        || Move.OwnerStateObject.ObjectID != Soldier.ObjectID || Move.GetMyTemplateName() != 'StandardMove')
        return false;
    Template = Move.GetMyTemplate();
    if (Template == none || Template.AbilityCosts.Length != 1)
        return false;
    Cost = X2AbilityCost_ActionPoints(Template.AbilityCosts[0]);
    return Cost != none && Cost.Class == class'X2AbilityCost_ActionPoints' && Cost.bMoveCost
        && !Cost.bFreeCost && Cost.AllowedTypes.Length > 0 && Cost.AllowedTypes.Length <= 16
        && !class'APX_MissionPlanner'.static.CanAttackWithActionPoints(Move, Soldier, Points);
}

/** Check the cast itself independently of whether the recipient can move.
 * Keep additional covering fire and unknown costs under the normal policy.
 */
function bool CanCompare(XComGameState_Unit SourceUnit, XComGameState_Ability Ability)
{
    local X2AbilityTemplate Template;

    Template = Ability.GetMyTemplate();
    if (Template == none || Template.AbilityCooldown == none
        || Template.AbilityCooldown.Class != class'X2AbilityCooldown_AidProtocol'
        || Template.AbilityTargetStyle == none || Template.AbilityTargetStyle.Class != class'X2AbilityTarget_Single'
        || Template.AbilityCosts.Length != 1)
        return false;
    CooldownTurns = Template.AbilityCooldown.iNumTurns;
    if (SourceUnit.HasSoldierAbility('ThreatAssessment'))
    {
        ++CooldownTurns;
        Reason = "additional_covering_fire";
        return false;
    }
    DefenseBonus = InstalledDefense(Ability);
    if (CooldownTurns <= 0 || DefenseBonus <= 0
        || !class'APX_ActionEconomy'.static.ProjectAfterAction(Ability, SourceUnit, CastPoints))
        return false;
    PointCost = SourceUnit.ActionPoints.Length - CastPoints.Length;
    AfterCast = CastPoints.Length;
    bCastBlocksMove = NoMovePoints(SourceUnit, CastPoints);
    return PointCost == 1;
}

/** Reprice one retained attack for the winning cast, including the actual
 * repeat gate. Project costs only on a private copy. A negative AfterShot
 * means the remaining pool is unknown or there is no verified shot.
 */
function ReadSequence(XComGameState_Unit SourceUnit, XComGameState_Ability Ability,
    const out array<StateObjectReference> VisibleEnemies)
{
    local XComGameState_Ability Shot;
    local array<name> Points;

    AfterShot = INDEX_NONE;
    bShotBlocksMove = false;
    if (!class'APX_ActionEconomy'.static.GetRetainedAttack(SourceUnit, Ability, VisibleEnemies,
        AttackID, AttackTargetID, AttackValue, Driver, StationaryFocusID))
        return;
    Shot = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(AttackID));
    Points = CastPoints;
    if (Shot == none || Shot.ObjectID != AttackID || Shot.OwnerStateObject.ObjectID != SourceUnit.ObjectID
        || !class'APX_ActionEconomy'.static.ProjectAfterAction(Shot, SourceUnit, Points, true,
            Shot.GetMyTemplateName() == 'PistolStandardShot'))
        return;
    AfterShot = Points.Length;
    bShotBlocksMove = NoMovePoints(SourceUnit, Points);
}

/** A pre-cast escape is not available in a sequence that exhausts this
 * specialist's AP. Only a shot that actually improves this cast's score
 * can displace an otherwise possible move. No other soldier spends AP.
 */
function string CasterExposure(int UnitID, float DefenseValue)
{
    if (Caster == none || Caster.ObjectID != UnitID || PointCost != 1)
        return "";
    if (AfterCast == 0)
        return "cast_spends_last_ap";
    if (bCastBlocksMove)
        return "cast_no_move_ap";
    if (bShotBlocksMove && AttackValue > 0.0
        && class'APX_ActionEconomy'.static.PreparationSequenceScore(DefenseValue, AttackValue) > DefenseValue)
    {
        if (AfterShot == 0)
            return "shot_spends_last_ap";
        return "shot_no_move_ap";
    }
    return "";
}

/** Only a moving specialist needs enough compatible points for both orders. */
function bool CanWait(XComGameState_Unit SourceUnit, XComGameState_Unit Mover, XComGameState_Ability Ability)
{
    local array<name> Points;

    if (!CanCompare(SourceUnit, Ability))
        return false;
    if (Mover != SourceUnit)
        return true;
    return CastPoints.Find(class'X2CharacterTemplateManager'.default.StandardActionPoint) != INDEX_NONE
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
        && class'APX_MissionPlanner'.static.ReadDetonationPathAP(Cache, Path, FMin(MaxCost, Visualizer.GetMobility()), 1) == 1;
}

/** Use the same directional risk scale as ScoreSupport, without a second health multiplier. */
function float RiskAt(XComGameState_Unit Soldier, TTile Tile)
{
    local StateObjectReference Ref;
    local XComGameState_Unit Enemy;
    local float Total, Worst, Risk;

    if (Exposure != none)
        return Exposure.RiskAt(Soldier, Tile, Contacts);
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

    bRouteCompared = true;
    ReadOrigin(Mover);
    EndRisk = RiskAt(Mover, Path[Path.Length - 1]);
    if (Exposure != none)
    {
        EndControl = Exposure.Bonus;
        EndGun = Exposure.GunValue;
        EndPullID = Exposure.PullID;
        EndBindID = Exposure.BindID;
        EndLanding = Exposure.LandingGate;
    }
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
    ReactionLanes = Lanes.Length;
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
    if (MoveRef.ObjectID == 0 || !`TACTICALRULES.GetGameRulesCache_Unit(Soldier.GetReference(), UnitCache)
        || UnitCache.UnitObjectRef.ObjectID != Soldier.ObjectID || UnitCache.AvailableActions.Length > 512
        || UnitCache.LastUpdateHistoryIndex != `XCOMHISTORY.GetCurrentHistoryIndex())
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
    // A cached escape does not remove a current risk of forced movement.
    // Reassess using the actual location after any committed action.
    if (Exposure != none && Exposure.Bonus > 0.0)
    {
        Basis = "current_pull_exposure";
        return Risk;
    }
    if (Caster == Soldier)
    {
        Basis = CasterExposure(Soldier.ObjectID, class'APX_CombatPlanner'.static.ScoreAidDefense(
            Soldier.GetCurrentStat(eStat_HP) / FMax(1.0, Soldier.GetMaxStat(eStat_HP)), Risk, Contacts.Length));
        if (Basis != "")
            return Risk;
        Basis = "mobility_unknown";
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
        Values[Index] = class'APX_CombatPlanner'.static.ScoreSupport(SourceUnit, Soldier, 'AidProtocol', Contacts, Exposure);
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
    local bool bCurrent;

    OtherIndex = INDEX_NONE;
    OtherID = 0;
    OtherValue = 0.0;
    OtherControl = 0.0;
    OtherPullID = 0;
    OtherBindID = 0;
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
        bCurrent = Exposure != none && (Basis == "no_move_points" || Basis == "standard_move_blocked"
            || Basis == "current_pull_exposure");
        if (bCurrent)
            Value += Exposure.Bonus + Exposure.GunValue;
        if (Value > OtherValue || (Value == OtherValue && Soldier.ObjectID < OtherID))
        {
            OtherIndex = Index;
            OtherValue = Value;
            OtherID = Soldier.ObjectID;
            OtherBasis = Basis;
            OtherControl = 0.0;
            OtherPullID = 0;
            OtherBindID = 0;
            if (bCurrent)
            {
                OtherControl = Exposure.Bonus;
                OtherPullID = Exposure.PullID;
                OtherBindID = Exposure.BindID;
                OtherLanding = Exposure.LandingGate;
            }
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
    // A proposed escape does not protect the exposed traveler. If a
    // confirmed pull mechanism threatens them, move and re-evaluate first
    // or keep their protection unless the other recipient already wins.
    if (OtherIndex != INDEX_NONE && OtherValue > FMax(0.0, PostValue) + Margin
        && (OriginControl <= 0.0 || OtherValue > Margin + OriginControl
            + class'APX_CombatPlanner'.static.ScoreAidDefense(Health, OriginRisk, Contacts.Length)))
    {
        Reason = "other_remains_exposed";
        return 2;
    }
    if (PostValue > 0.0)
        return 0;
    if (MoveScore + Margin < 0.5
        * (class'APX_CombatPlanner'.static.ScoreAidDefense(Health, OriginRisk, Contacts.Length) + OriginControl + OriginGun))
    {
        Reason = "weak_move";
        return 0;
    }
    Reason = "move_then_recheck";
    return 1;
}

/** Freeze only committed origin data before alternate locations overwrite the
 * per-tile estimate. A route is never copied into the soldier's game state.
 */
function ReadOrigin(XComGameState_Unit Mover)
{
    OriginRisk = RiskAt(Mover, Mover.TileLocation);
    if (Exposure != none)
    {
        OriginControl = Exposure.Bonus;
        OriginGun = Exposure.GunValue;
        OriginPullID = Exposure.PullID;
        OriginBindID = Exposure.BindID;
        OriginLanding = Exposure.LandingGate;
    }
}

/** With no usable movement order, compare protection at the actual location.
 * Keep the original legal target on a tie or a marginal improvement.
 */
function int SelectStationary(float Health)
{
    Reaction = "no_move_order";
    Reason = "current_position";
    ProjectedValue = FMax(0.0, class'APX_CombatPlanner'.static.ScoreAidDefense(
        Health, OriginRisk, Contacts.Length)) + OriginControl + OriginGun;
    if (OtherIndex != INDEX_NONE && OtherValue > ProjectedValue + 2.0 + FMin(4.0, float(CooldownTurns)))
    {
        Reason = "other_current_exposure";
        return 2;
    }
    return 0;
}

/** Compare one legal cast after the squad scan. Movement needs a valid route
 * and compatible AP. Retargeting the same cast requires neither an escape
 * nor another point for the specialist. Never book a follow-up.
 */
function int Compare(XComGameState_Unit SourceUnit, XComGameState_Unit Mover, XComGameState_Ability Ability,
    AvailableAction Action, int TargetIndex, float BestScore, int HistoryIndex,
    const out array<StateObjectReference> VisibleEnemies, out array<TTile> ProposedPath,
    out float ProposedScore, out string ProposedEvidence)
{
    local float Health;
    local int RouteIndex, Choice;
    local array<TTile> CandidatePath;

    RouteIndex = Routes.Find('UnitID', Mover.ObjectID);
    AfterCast = INDEX_NONE;
    AfterShot = INDEX_NONE;
    if (RouteIndex == INDEX_NONE && Action.AvailableTargets.Length < 2)
        return 0;
    Reason = "unsupported_order";
    Reaction = "unchecked";
    OtherBasis = "unchecked";
    if (VisibleEnemies.Length > 16 || Action.AvailableTargets.Length > 16
        || class'APX_ActionEconomy'.static.HasVisibleRulerReaction(SourceUnit, VisibleEnemies))
        return 0;
    if (RouteIndex != INDEX_NONE)
    {
        CandidatePath = Routes[RouteIndex].Path;
        if (!IsBlue(Mover, CandidatePath) || !CanWait(SourceUnit, Mover, Ability))
        {
            if (Action.AvailableTargets.Length < 2)
                return 0;
            RouteIndex = INDEX_NONE;
        }
    }
    if (RouteIndex == INDEX_NONE && !CanCompare(SourceUnit, Ability))
        return 0;
    ReadContacts(SourceUnit, VisibleEnemies, Contacts, PossibleReactions);
    if (PossibleReactions.Find(INDEX_NONE) != INDEX_NONE)
    {
        Reason = "incomplete_contacts";
        Reaction = "unknown";
        return 0;
    }
    if (Contacts.Length == 0)
        return 0;
    Exposure = class'APX_AidExposure'.static.Capture(SourceUnit, Ability, Contacts, SharedPulls);
    ReadSequence(SourceUnit, Ability, VisibleEnemies);
    if (Mover == SourceUnit && RouteIndex != INDEX_NONE
        && (AttackValue >= Routes[RouteIndex].Score
            || BestScore > class'APX_CombatPlanner'.static.ScoreSupport(SourceUnit, Mover, 'AidProtocol', Contacts, Exposure)))
    {
        Reason = "sequence_unverified";
        if (AttackValue > 0.0)
            Reason = "preserve_attack";
        return 0;
    }
    FindOther(SourceUnit, Action, TargetIndex);
    Health = Mover.GetCurrentStat(eStat_HP) / FMax(1.0, Mover.GetMaxStat(eStat_HP));
    if (RouteIndex == INDEX_NONE)
    {
        ReadOrigin(Mover);
        Choice = SelectStationary(Health);
    }
    else
    {
        ReadRoute(Mover, CandidatePath, HistoryIndex);
        ProjectedValue = FMax(0.0, class'APX_CombatPlanner'.static.ScoreAidDefense(Health, EndRisk, Contacts.Length))
            + EndControl + EndGun;
        Choice = SelectOrder(Health, Routes[RouteIndex].Score, ProjectedValue);
    }
    if (Choice == 1)
    {
        ProposedPath = CandidatePath;
        ProposedScore = Routes[RouteIndex].Score;
        ProposedEvidence = Routes[RouteIndex].Evidence;
    }
    if (Choice == 2)
        ProposedScore = class'APX_ActionEconomy'.static.PreparationSequenceScore(OtherValue, AttackValue);
    return Choice;
}

/** Match only the cast examined here or the exact traveler chosen instead.
 * A later emergency order must remain independent of this comparison.
 */
function bool MatchesOrder(XComGameState_Unit Soldier, const out AvailableAction Action,
    bool bMove, string Planner)
{
    if (Caster == none || Soldier == none || CastID <= 0 || Action.AbilityObjectRef.ObjectID != CastID)
        return false;
    if (bMove)
        return Planner == "mission" && Soldier.ObjectID == TravelerID;
    return Soldier == Caster;
}

/** Recheck the cast in the live frame. When movement won instead, the
 * original cast must also still be offered. The controller checks the
 * selected order separately against the same player and map.
 */
function bool CurrentCast(APX_ContactApproach Approach, int PlayerID, int HistoryIndex,
    const out AvailableAction Action, bool bMove, int Slot)
{
    local XComGameState_Ability Ability;
    local XComGameState_Unit Recipient;
    local array<TTile> NoPath;

    if (bMove)
        Slot = CastSlot;
    if (Driver == none || Caster == none || Slot < 0 || Slot >= Action.AvailableTargets.Length
        || Action.AbilityObjectRef.ObjectID != CastID || Action.bFreeAim
        || Action.AvailableTargets[Slot].AdditionalTargets.Length != 0)
        return false;
    Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(CastID));
    Recipient = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(
        Action.AvailableTargets[Slot].PrimaryTarget.ObjectID));
    if (Ability == none || Ability.ObjectID != CastID || Ability.bRemoved || Ability.GetMyTemplateName() != 'AidProtocol'
        || Ability.OwnerStateObject.ObjectID != Caster.ObjectID || Ability.IsCoolingDown()
        || Ability.GetMyTemplate() == none || Ability.GetMyTemplate().CanAfford(Ability, Caster) != 'AA_Success'
        || Recipient == none || Recipient.ObjectID != Action.AvailableTargets[Slot].PrimaryTarget.ObjectID
        || Recipient.bRemoved || Recipient.bRemovedFromPlay || !Recipient.IsAlive()
        || Recipient.IsIncapacitated() || Recipient.GetAssociatedPlayerID() != PlayerID
        || !Caster.IsFriendlyUnit(Recipient) || Recipient.IsUnitAffectedByEffectName('AidProtocol'))
        return false;
    return !bMove || Approach.Ready(Driver, PlayerID, HistoryIndex, Caster, false, NoPath, Action, CastSlot);
}

/** Keep the three evaluated positions distinct. Resolve each stored ID
 * against the captured lanes only, without re-reading history or the map.
 */
private function string PullEvidence()
{
    if (Exposure == none || (OriginPullID <= 0 && EndPullID <= 0 && OtherPullID <= 0))
        return "";
    return "pull_history=" $ Exposure.DecisionIndex @ "pull_cast=" $ CastID @ "pull_ready=unverified"
        @ "end_pull=" $ EndPullID @ "end_bind=" $ EndBindID
        @ Exposure.DescribePull("origin", OriginPullID, OriginLanding) @ Exposure.DescribePull("end", EndPullID, EndLanding)
        @ Exposure.DescribePull("other", OtherPullID, OtherLanding);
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
        @ "caster_after_aid=" $ AfterCast @ "retained_ability=" $ AttackID
        @ "retained_target=" $ AttackTargetID @ "retained_value=" $ AttackValue @ "caster_after_shot=" $ AfterShot
        @ "route_estimate=" $ string(bRouteCompared) @ "origin_pull=" $ OriginPullID
        @ "origin_bind=" $ OriginBindID @ "origin_control_value=" $ OriginControl
        @ "end_control_value=" $ EndControl @ "other_pull=" $ OtherPullID
        @ "other_bind=" $ OtherBindID @ "other_control_value=" $ OtherControl
        @ PullEvidence() @ "future_order=unverified";
}
