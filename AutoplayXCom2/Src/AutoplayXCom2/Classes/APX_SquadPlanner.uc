// Bounded concealed-ambush preparation using stock player-visible previews.
// This planner never transfers units to an AI player or runs an enemy tree.
class APX_SquadPlanner extends Object config(AutoplayXCom2)
    dependson(X2GameRuleset, X2TacticalGameRulesetDataStructures,
        X2GameRulesetVisibilityDataStructures, XGTacticalGameCoreNativeBase);

var config int MaxCandidateTiles;
var config int MaxPreparationActionsPerTurn;

/** Keep the existing per-turn ceiling on concealed preparation. */
static function bool CanPrepare(bool bSquadConcealed, bool bOffensive,
    int PreparationCount, int PreparationLimit)
{
    return bSquadConcealed && bOffensive && PreparationCount < PreparationLimit;
}

/** Retain the patrol planner's legacy AP prefilter. */
static function bool CanStageMove(int StandardAP, int ReactionCost, bool bUsefulShot)
{
    return StandardAP >= 2 && StandardAP > ReactionCost && !bUsefulShot;
}

static function bool DetectedOnTile(bool bClearLOS, float DistanceSquared,
    float SightRadius, float DetectionRadius, bool bIgnoresDetectionDistance)
{
    if (!bClearLOS || DistanceSquared > SightRadius * SightRadius)
        return false;
    return bIgnoresDetectionDistance || DistanceSquared <= DetectionRadius * DetectionRadius;
}

static function bool IsLocalSoldier(XComGameState_Unit UnitState, int PlayerID)
{
    return UnitState != none && UnitState.GetAssociatedPlayerID() == PlayerID
        && UnitState.GetTeam() == eTeam_XCom && UnitState.IsAlive()
        && !UnitState.IsIncapacitated() && !UnitState.IsCivilian()
        && UnitState.GetMyTemplate() != none && !UnitState.GetMyTemplate().bIsCosmetic && !UnitState.bRemovedFromPlay;
}

static function bool SquadIsConcealed(int PlayerID)
{
    local XComGameState_Unit Soldier;
    local int Count;

    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Soldier)
    {
        if (!IsLocalSoldier(Soldier, PlayerID))
            continue;
        ++Count;
        if (!Soldier.IsSquadConcealed())
            return false;
    }
    return Count > 1;
}

// A concealed first shot is not a coordinated ambush when the other soldiers
// cannot cover the same pod. Keep this as a soft score penalty, never a new
// gameplay action or a hard ban on legal attacks.
static function float OpeningSupportPenalty(int ReadySupport, bool bConcealed,
    bool bUrgent, bool bOpenerExposed)
{
    if (!bConcealed || bUrgent)
        return 0.0;
    if (bOpenerExposed)
        return float(Max(0, 2 - ReadySupport)) * 18.0 + 10.0;
    return float(Max(0, 2 - ReadySupport)) * 18.0;
}

static function bool OpeningReactionReserveReady(int OrdinaryPoints, int PistolPoints,
    bool bOrdinaryShotAffordable, bool bPistolShotAffordable)
{
    return (OrdinaryPoints > 0 && bOrdinaryShotAffordable)
        || (PistolPoints > 0 && bPistolShotAffordable);
}

// Only our own installed reaction abilities and their current native costs.
// CanActivateAbility would reject a concealed overwatcher until the opener
// reveals the squad. Cost readiness is a potential, not a future target check.
static function bool HasAffordableOpeningReaction(XComGameState_Unit Soldier,
    name AbilityName, optional XComGameState_Unit Enemy)
{
    local StateObjectReference AbilityRef;
    local XComGameState_Ability Ability;

    AbilityRef = Soldier.FindAbility(AbilityName);
    Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(AbilityRef.ObjectID));
    return Ability != none && !Ability.bRemoved && Ability.ObjectID == AbilityRef.ObjectID
        && Ability.OwnerStateObject.ObjectID == Soldier.ObjectID
        && Ability.GetMyTemplate() != none
        && Ability.GetMyTemplate().CanAfford(Ability, Soldier) == 'AA_Success'
        && (Enemy == none || (HasAmbushShotAmmo(Soldier, Ability)
            && IsAmbushReactionTarget(Ability, Soldier, Enemy)));
}

/** Match the actual retained reserve type to a funded reaction and, when supplied, the chosen threat. */
static function bool HasReadyOpeningOverwatch(XComGameState_Unit Soldier,
    optional XComGameState_Unit Enemy)
{
    local int OrdinaryPoints, PistolPoints;

    if (Soldier == none)
        return false;
    OrdinaryPoints = Soldier.NumReserveActionPoints(
        class'X2CharacterTemplateManager'.default.OverwatchReserveActionPoint);
    PistolPoints = Soldier.NumReserveActionPoints(
        class'X2CharacterTemplateManager'.default.PistolOverwatchReserveActionPoint);
    if (OrdinaryPoints <= 0 && PistolPoints <= 0)
        return false;
    // Suppression, KillZone and ReserveInterrupt have distinct conditions;
    // their reserve points do not establish an ordinary reaction lane.
    return OpeningReactionReserveReady(OrdinaryPoints, PistolPoints,
        HasAffordableOpeningReaction(Soldier, 'OverwatchShot', Enemy)
            || HasAffordableOpeningReaction(Soldier, 'LongWatchShot', Enemy),
        HasAffordableOpeningReaction(Soldier, 'PistolOverwatchShot', Enemy));
}

/** Count a current shot on this hostile or an already funded reaction.
 * The option to arm still requires another action and earns no credit yet.
 * Inspect at most six distinct partners, stopping after two witnesses.
 */
static function int CountRangedOpeningSupport(XComGameState_Unit Opener,
    XComGameState_Unit Enemy)
{
    local XComGameState_Unit Friend;
    local GameRulesCache_VisibilityInfo Visibility;
    local int Scanned, Count;
    local array<int> Seen;
    local float SightDistance;
    local bool bReadyOverwatch;

    if (Opener == none || Enemy == none || `XWORLD == none || `TACTICALRULES == none)
        return 0;
    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Friend)
    {
        ++Scanned;
        if (Scanned > 96 || Seen.Length >= 6)
            break;
        if (Friend == none || Friend.ObjectID == Opener.ObjectID
            || !IsLocalSoldier(Friend, Opener.GetAssociatedPlayerID())
            || !Friend.IsAbleToAct() || Seen.Find(Friend.ObjectID) != INDEX_NONE)
            continue;
        Seen.AddItem(Friend.ObjectID);
        if (class'APX_HazardKnowledge'.static.HasBlockingHazard(Friend, Friend.TileLocation))
            continue;
        bReadyOverwatch = ReadAmbushReactionConcealment(Friend) == 'revealed'
            && HasReadyOpeningOverwatch(Friend, Enemy);
        if (Friend.NumActionPoints() <= 0 && !bReadyOverwatch)
            continue;
        SightDistance = `METERSTOUNITS(Friend.GetVisibilityRadius());
        Visibility.DefaultTargetDist = -1.0;
        if (SightDistance <= 0.0 || !`XWORLD.CanSeeTileToTile(Friend.TileLocation,
            Enemy.TileLocation, Visibility)
            || Visibility.DefaultTargetDist < 0.0 || Visibility.DefaultTargetDist > Square(SightDistance))
            continue;
        if (bReadyOverwatch || HasCurrentOpeningShot(Friend, Enemy))
            ++Count;
        if (Count >= 2)
            break;
    }
    return Count;
}

// Only ordinary legal ranged openers. Do not apply this to the Berserker
// melee objective, healing, mission interactions, or already revealed squads.
static function float UnsupportedOpeningPenaltyForAction(
    XComGameState_Unit Opener, AvailableAction Candidate, int TargetIndex)
{
    local XComGameState_Ability Ability;
    local XComGameState_Unit Enemy;
    local vector EnemyPosition, OpenerPosition;
    local float Angle;
    local ECoverType Cover;
    local name AbilityName;

    if (Opener == none || !Opener.IsConcealed()
        || !SquadIsConcealed(Opener.GetAssociatedPlayerID())
        || class'APX_MissionPlanner'.static.HasActiveMissionDeadline()
        || TargetIndex < 0 || TargetIndex >= Candidate.AvailableTargets.Length
        || Candidate.AvailableCode != 'AA_Success')
        return 0.0;
    Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(
        Candidate.AbilityObjectRef.ObjectID));
    if (Ability == none || Ability.OwnerStateObject.ObjectID != Opener.ObjectID)
        return 0.0;
    AbilityName = Ability.GetMyTemplateName();
    if (AbilityName != 'StandardShot' && AbilityName != 'PistolStandardShot'
        && AbilityName != 'SniperStandardFire')
        return 0.0;
    Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(
        Candidate.AvailableTargets[TargetIndex].PrimaryTarget.ObjectID));
    if (Enemy == none || !Opener.IsEnemyUnit(Enemy))
        return 0.0;
    EnemyPosition = `XWORLD.GetPositionFromTileCoordinates(Enemy.TileLocation);
    OpenerPosition = `XWORLD.GetPositionFromTileCoordinates(Opener.TileLocation);
    Cover = `XWORLD.GetCoverTypeForTarget(EnemyPosition, OpenerPosition, Angle);
    return OpeningSupportPenalty(CountRangedOpeningSupport(Opener, Enemy),
        true, false, Cover == CT_None);
}

/** Select a native, currently available, self-targeted Overwatch ability owned by this soldier. */
static function bool FindOverwatch(XComGameState_Unit Soldier,
    out AvailableAction Action, out int TargetIndex, out int PointCost,
    optional XComGameState_Unit Enemy, optional bool bContactPreview, optional out int RemainingLOS,
    optional out float ReactionValue)
{
    local GameRulesCache_Unit Cache;
    local AvailableAction Candidate;
    local XComGameState_Ability Ability, Reaction;
    local X2AbilityCost Cost;
    local X2AbilityCost_ActionPoints APCost;
    local int SelfIndex, CostPoints;
    local float Value;

    ReactionValue = 0.0;
    PointCost = 100;
    TargetIndex = INDEX_NONE;
    if (!`TACTICALRULES.GetGameRulesCache_Unit(Soldier.GetReference(), Cache)
        || (bContactPreview && (Enemy == none || Cache.AvailableActions.Length > 80)))
        return false;
    foreach Cache.AvailableActions(Candidate)
    {
        if (Candidate.AvailableCode != 'AA_Success' || !Candidate.bInputTriggered || Candidate.bFreeAim)
            continue;
        Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Candidate.AbilityObjectRef.ObjectID));
        if (Ability == none || Ability.OwnerStateObject.ObjectID != Soldier.ObjectID
            || Ability.GetMyTemplate() == none
            || class'APX_CombatPlanner'.default.OverwatchAbilities.Find(Ability.GetMyTemplateName()) == INDEX_NONE)
            continue;
        SelfIndex = class'APX_CombatPlanner'.static.FindSelfTarget(Candidate, Soldier.ObjectID);
        if (Candidate.AvailableTargets.Length > 0 && SelfIndex == INDEX_NONE)
            continue;
        if (Enemy != none)
        {
            Reaction = class'APX_CombatPlanner'.static.ResolveStockReactionShot(Soldier, Ability);
            if (!HasAmbushShotAmmo(Soldier, Reaction)
                || (!bContactPreview && !IsAmbushReactionTarget(Reaction, Soldier, Enemy)))
                continue;
        }
        CostPoints = 1;
        foreach Ability.GetMyTemplate().AbilityCosts(Cost)
        {
            APCost = X2AbilityCost_ActionPoints(Cost);
            if (APCost != none)
                CostPoints = Max(CostPoints, APCost.GetPointCost(Ability, Soldier));
        }
        if (bContactPreview)
        {
            Value = RevealedContactReactionValue(Soldier, Enemy, Reaction, CostPoints, RemainingLOS);
            if (Value <= ReactionValue)
                continue;
            ReactionValue = Value;
        }
        else if (CostPoints >= PointCost)
            continue;
        Action = Candidate;
        TargetIndex = SelfIndex;
        PointCost = CostPoints;
    }
    return PointCost < 100;
}

static function bool IsDestructiveTraversal(name TraversalName)
{
    return TraversalName == 'eTraversal_BreakWindow' || TraversalName == 'eTraversal_KickDoor'
        || TraversalName == 'eTraversal_BreakWall' || TraversalName == 'eTraversal_Phasing';
}

static function bool PreparationPathIsSafe(XComGameState_Unit Soldier,
    const out array<TTile> Path, optional out int RemainingConcealmentChecks)
{
    local array<PathPoint> Points;
    local TTile Tile;
    local int Index;
    local float StartSupport;
    local string ConcealmentReason;

    if (Soldier == none || Path.Length < 2)
        return false;
    StartSupport = class'APX_MissionPlanner'.static.NearestSupportDistance(Soldier, Soldier.TileLocation);
    class'X2PathSolver'.static.GetPathPointsFromPath(Soldier, Path, Points);
    if (Points.Length < 2)
        return false;
    for (Index = 1; Index < Path.Length; ++Index)
    {
        Tile = Path[Index];
        if (!class'APX_MissionPlanner'.static.IsKnownCombatTile(Tile)
            || (!class'APX_FullIntel'.default.EnableFullIntel
                && !class'X2TacticalVisibilityHelpers'.static.CanSquadSeeLocation(
                    Soldier.GetAssociatedPlayerID(), Tile))
            || class'APX_HazardKnowledge'.static.HasBlockingHazard(Soldier, Tile)
            || Tile.Z > Soldier.TileLocation.Z + 1
            || !class'APX_MissionPlanner'.static.IsSupportedAdvanceStep(StartSupport,
                class'APX_MissionPlanner'.static.NearestSupportDistance(Soldier, Tile)))
            return false;
    }
    // A preparation route must be assessed rather than assumed safe. The
    // common estimator alone handles detectors/traversal and SDK exceptions;
    // it uses the same controller-owned work budget as ordinary movement.
    if (Soldier.IsConcealed()
        && class'APX_ConcealmentPlanner'.static.InspectPathRisk(
            Soldier, Path, ConcealmentReason, RemainingConcealmentChecks))
        return false;
    return true;
}

// Preparing a shot while concealed must still leave a reasonable position
// after the opener reveals the squad. This is a bounded planner allowance,
// not a claim about native hit probability or unseen enemy intentions.
static function bool PreparationRiskAllowed(float CurrentRisk, float CandidateRisk)
{
    return CandidateRisk <= FMax(0.0, CurrentRisk) + FMax(6.0, CurrentRisk * 0.25);
}

/** Test the exact native target of an armed or currently available reaction. */
private static function bool IsAmbushReactionTarget(XComGameState_Ability Shot,
    XComGameState_Unit Soldier, XComGameState_Unit Enemy)
{
    return Shot != none && Shot.GetMyTemplate() != none
        && Shot.GetMyTemplate().AbilityTargetStyle != none
        && Shot.GetMyTemplate().AbilityTargetStyle.Class == class'X2AbilityTarget_Single'
        && class'APX_CombatPlanner'.static.IsCurrentReactionTarget(
            Shot.GetMyTemplate(), Shot, Soldier, Enemy);
}

/** Read ammo costs without requiring reserve AP that a proposed arming action has yet to create. */
private static function bool HasAmbushShotAmmo(XComGameState_Unit Soldier,
    XComGameState_Ability Shot)
{
    local X2AbilityCost Cost;

    if (Shot == none || Shot.GetMyTemplate() == none || Shot.GetMyTemplate().AbilityCosts.Length > 16
        || Shot.SourceWeapon.ObjectID <= 0
        || Shot.GetSourceWeapon() == none)
        return false;
    foreach Shot.GetMyTemplate().AbilityCosts(Cost)
    {
        if (X2AbilityCost_Ammo(Cost) != none && Cost.CanAfford(Shot, Soldier) != 'AA_Success')
            return false;
    }
    return true;
}

/** Restrict move forecasts to the stock direct-fire templates with understood movement rules. */
private static function bool IsAmbushDirectShot(name AbilityName)
{
    return AbilityName == 'StandardShot' || AbilityName == 'PistolStandardShot'
        || AbilityName == 'SniperStandardFire';
}

/** Match a selected native target without guessing about other contacts or compound orders. */
private static function int SingleAmbushTargetID(AvailableAction Action, int TargetIndex)
{
    if (Action.AvailableCode != 'AA_Success' || !Action.bInputTriggered || Action.bFreeAim
        || TargetIndex < 0 || TargetIndex >= Action.AvailableTargets.Length
        || Action.AvailableTargets[TargetIndex].AdditionalTargets.Length != 0)
        return 0;
    return Action.AvailableTargets[TargetIndex].PrimaryTarget.ObjectID;
}

/** Check the selected opening and resolve its current squad-visible hostile target. */
private static function XComGameState_Unit ReadAmbushTarget(XComGameState_Unit Opener,
    AvailableAction OpeningAction, int OpeningTargetIndex)
{
    local XComGameState_Ability Ability;
    local XComGameState_Unit Enemy;
    local array<StateObjectReference> SquadEnemies;
    local int TargetID;

    TargetID = SingleAmbushTargetID(OpeningAction, OpeningTargetIndex);
    if (TargetID <= 0)
        return none;
    Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(
        OpeningAction.AbilityObjectRef.ObjectID));
    if (Ability == none || Ability.OwnerStateObject.ObjectID != Opener.ObjectID
        || Ability.GetMyTemplate() == none || Ability.GetMyTemplate().Hostility != eHostility_Offensive
        || X2AbilityTarget_Single(Ability.GetMyTemplate().AbilityTargetStyle) == none)
        return none;
    Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(TargetID));
    if (Enemy == none || Enemy.GetMyTemplate() == none
        || class'APX_CombatPlanner'.static.IsReclaimableControlledSquadmate(Opener, Enemy))
        return none;
    class'APX_MissionPlanner'.static.GetImmediateThreats(Opener, SquadEnemies);
    if (!class'APX_CombatPlanner'.static.IsVisibleHostile(Opener, Enemy, SquadEnemies))
        return none;
    return Enemy;
}

/** A native direct shot must already list this exact target. No remote
 * preview, support action or unspent AP alone can establish that fact.
 */
private static function bool HasCurrentOpeningShot(XComGameState_Unit Soldier, XComGameState_Unit Enemy)
{
    local GameRulesCache_Unit Cache;
    local AvailableAction Action;
    local XComGameState_Ability Shot;
    local int Index;

    if (Soldier.NumActionPoints() <= 0 || !`TACTICALRULES.GetGameRulesCache_Unit(Soldier.GetReference(), Cache)
        || Cache.UnitObjectRef.ObjectID != Soldier.ObjectID || Cache.AvailableActions.Length > 128
        || Cache.LastUpdateHistoryIndex != `XCOMHISTORY.GetCurrentHistoryIndex())
        return false;
    foreach Cache.AvailableActions(Action)
    {
        if (Action.AvailableCode != 'AA_Success' || !Action.bInputTriggered || Action.bFreeAim
            || Action.AvailableTargets.Length > 64)
            continue;
        Shot = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Action.AbilityObjectRef.ObjectID));
        if (Shot == none || Shot.bRemoved || Shot.ObjectID != Action.AbilityObjectRef.ObjectID
            || Shot.OwnerStateObject.ObjectID != Soldier.ObjectID || Shot.GetMyTemplate() == none
            || !IsAmbushDirectShot(Shot.GetMyTemplateName())
            || !HasAmbushShotAmmo(Soldier, Shot)
            || Shot.GetMyTemplate().CanAfford(Shot, Soldier) != 'AA_Success')
            continue;
        for (Index = 0; Index < Action.AvailableTargets.Length; ++Index)
        {
            if (SingleAmbushTargetID(Action, Index) == Enemy.ObjectID)
                return true;
        }
    }
    return false;
}

/** Find a native legal shot on the opener's hostile or configured support for the opener. */
private static function string ReadAmbushCurrentRole(XComGameState_Unit Soldier,
    XComGameState_Unit Opener, XComGameState_Unit Enemy, const out GameRulesCache_Unit Cache)
{
    local AvailableAction Candidate;
    local XComGameState_Ability Ability;
    local int Index, RoleTarget;
    local bool bSupport;
    local name AbilityName;

    foreach Cache.AvailableActions(Candidate)
    {
        if (Candidate.AvailableCode != 'AA_Success' || !Candidate.bInputTriggered || Candidate.bFreeAim)
            continue;
        Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Candidate.AbilityObjectRef.ObjectID));
        if (Ability == none || Ability.bRemoved || Ability.ObjectID != Candidate.AbilityObjectRef.ObjectID
            || Ability.OwnerStateObject.ObjectID != Soldier.ObjectID || Candidate.AvailableTargets.Length > 64
            || Ability.GetMyTemplate() == none
            || X2AbilityTarget_Single(Ability.GetMyTemplate().AbilityTargetStyle) == none)
            continue;
        AbilityName = Ability.GetMyTemplateName();
        if (IsAmbushDirectShot(AbilityName) && (!HasAmbushShotAmmo(Soldier, Ability)
            || Ability.GetMyTemplate().CanAfford(Ability, Soldier) != 'AA_Success'))
            continue;
        bSupport = class'APX_CombatPlanner'.default.SupportAbilities.Find(AbilityName) != INDEX_NONE;
        if (!bSupport && (Ability.GetMyTemplate().Hostility != eHostility_Offensive
            || X2AbilityToHitCalc_StandardAim(Ability.GetMyTemplate().AbilityToHitCalc) == none
            || X2AbilityToHitCalc_StandardAim(Ability.GetMyTemplate().AbilityToHitCalc).bMeleeAttack))
            continue;
        RoleTarget = Enemy.ObjectID;
        if (bSupport)
            RoleTarget = Opener.ObjectID;
        for (Index = 0; Index < Candidate.AvailableTargets.Length; ++Index)
        {
            if (SingleAmbushTargetID(Candidate, Index) != RoleTarget)
                continue;
            if (bSupport)
                return "support:" $ AbilityName;
            return "shot:" $ AbilityName;
        }
    }
    return "";
}

/** Check supported target conditions independent of the origin tile. Visibility is sampled after movement. */
private static function bool AmbushMoveTargetAllowed(XComGameState_Ability Shot,
    XComGameState_Unit Soldier, XComGameState_Unit Enemy)
{
    local X2Condition Condition;
    local X2Condition_Visibility Visibility;

    if (Shot == none || Shot.GetMyTemplate() == none || Shot.GetMyTemplate().AbilityTargetStyle == none
        || Shot.GetMyTemplate().AbilityTargetStyle.Class != class'X2AbilityTarget_Single')
        return false;
    foreach Shot.GetMyTemplate().AbilityTargetConditions(Condition)
    {
        Visibility = X2Condition_Visibility(Condition);
        if (Visibility != none)
        {
            if (Visibility.bNoEnemyViewers || Visibility.bRequireMatchCoverType
                || Visibility.bRequireNotMatchCoverType || Visibility.bActAsSquadsight
                || Visibility.bVisibleToAnyAlly || Visibility.bExcludeGameplayVisible
                || Visibility.RequireGameplayVisibleTags.Length != 0)
                return false;
        }
        else if (Condition == none
            || (Condition.Class != class'X2Condition_UnitProperty'
                && Condition.Class != class'X2Condition_UnitEffects'
                && Condition.Class != class'X2Condition_EverVigilant')
            || Condition.MeetsCondition(Enemy) != 'AA_Success'
            || Condition.MeetsConditionWithSource(Enemy, Soldier) != 'AA_Success'
            || Condition.AbilityMeetsCondition(Shot, Enemy) != 'AA_Success')
            return false;
    }
    return true;
}

/** Check post-move typed AP for each owned stock shot or its exact linked reaction arming action. */
private static function CollectAmbushMoveShots(XComGameState_Unit Soldier,
    XComGameState_Unit Enemy, const out GameRulesCache_Unit Cache, bool bCanArm,
    out array<XComGameState_Ability> Shots, out string Reason)
{
    local AvailableAction Candidate;
    local XComGameState_Ability Ability, Shot;
    local array<name> Points;
    local name AbilityName;
    local bool bLacksAP, bLacksAmmo;

    Shots.Length = 0;
    Reason = "post_move_ap";
    if (!class'APX_MissionPlanner'.static.ActionPointsAfterBlueMove(Soldier, Points) || Points.Length == 0)
        return;
    Reason = "no_legal_role";
    foreach Cache.AvailableActions(Candidate)
    {
        if ((Candidate.AvailableCode != 'AA_Success' && Candidate.AvailableCode != 'AA_NoTargets')
            || !Candidate.bInputTriggered || Candidate.bFreeAim)
            continue;
        Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Candidate.AbilityObjectRef.ObjectID));
        if (Ability == none || Ability.OwnerStateObject.ObjectID != Soldier.ObjectID
            || Ability.GetMyTemplate() == none)
            continue;
        AbilityName = Ability.GetMyTemplateName();
        Shot = Ability;
        if (!IsAmbushDirectShot(AbilityName))
        {
            if (!bCanArm || Candidate.AvailableCode != 'AA_Success'
                || class'APX_CombatPlanner'.default.OverwatchAbilities.Find(AbilityName) == INDEX_NONE
                || (Candidate.AvailableTargets.Length > 0
                    && class'APX_CombatPlanner'.static.FindSelfTarget(Candidate, Soldier.ObjectID) == INDEX_NONE))
                continue;
            Shot = class'APX_CombatPlanner'.static.ResolveStockReactionShot(Soldier, Ability);
        }
        if (Ability.GetMyTemplate().CheckShooterConditions(Ability, Soldier) != 'AA_Success'
            || !AmbushMoveTargetAllowed(Shot, Soldier, Enemy))
            continue;
        if (!class'APX_MissionPlanner'.static.CanAttackWithActionPoints(Ability, Soldier, Points))
        {
            bLacksAP = true;
            continue;
        }
        if (!HasAmbushShotAmmo(Soldier, Shot) || (Shot != Ability && !HasAmbushShotAmmo(Soldier, Ability)))
        {
            bLacksAmmo = true;
            continue;
        }
        Shots.AddItem(Shot);
    }
    if (Shots.Length > 0)
        Reason = "move_candidate";
    else if (bLacksAmmo)
        Reason = "post_move_ammo";
    else if (bLacksAP)
        Reason = "post_move_ap";
}

/** Sample actual direct LOS once per tile and test the weapon range of each funded shot. */
private static function XComGameState_Ability ReadAmbushMoveLane(XComGameState_Unit Soldier,
    XComGameState_Unit Enemy, TTile Tile, const out array<XComGameState_Ability> Shots,
    out int RemainingLOS, out int ProbeStatus)
{
    local GameRulesCache_VisibilityInfo Visibility;
    local XComGameState_Ability Shot;
    local float MinRange, MaxRange;

    ProbeStatus = 0;
    if (RemainingLOS <= 0 || `TACTICALRULES.VisibilityMgr == none)
    {
        ProbeStatus = -1;
        return none;
    }
    --RemainingLOS;
    Visibility.SourceID = Soldier.ObjectID;
    Visibility.TargetID = Enemy.ObjectID;
    if (!`TACTICALRULES.VisibilityMgr.GetVisibilityInfoFromRemoteLocation(
            Soldier.ObjectID, Tile, Enemy.ObjectID, Visibility))
    {
        ProbeStatus = -1;
        return none;
    }
    if (!Visibility.bClearLOS || !Visibility.bVisibleDefaultToDefault || Visibility.bBeyondSightRadius
        || Visibility.bConcealedTrace || Visibility.DefaultTargetDist < 0.0
        || Visibility.DefaultTargetDist > Square(`METERSTOUNITS(Soldier.GetVisibilityRadius())))
        return none;
    foreach Shots(Shot)
    {
        Shot.GetValidWeaponRange(MinRange, MaxRange);
        if (MaxRange <= 0.0)
            MaxRange = `METERSTOUNITS(Soldier.GetVisibilityRadius());
        if (MinRange >= 0.0 && MaxRange > MinRange
            && class'Helpers'.static.IsUnitInRangeFromLocations(
                Soldier, Enemy, Tile, Enemy.TileLocation, MinRange, MaxRange)
            && X2AbilityTarget_Single(Shot.GetMyTemplate().AbilityTargetStyle).
                ValidatePrimaryTargetOptionFromRemoteLocation(Soldier, Tile, Enemy))
            return Shot;
    }
    return none;
}

/** Rank an affordable, loaded reaction by the weapon's nominal damage per arming AP.
 * Require a direct current lane. Movement after contact and actual hits remain unknown. */
private static function float RevealedContactReactionValue(XComGameState_Unit Soldier, XComGameState_Unit Enemy,
    XComGameState_Ability Shot, int PointCost, out int RemainingLOS)
{
    local X2WeaponTemplate Weapon;
    local XComGameState_Item Item;
    local array<XComGameState_Ability> Shots;
    local int ProbeStatus;

    if (RemainingLOS <= 0 || PointCost > Soldier.NumActionPoints()
        || !AmbushMoveTargetAllowed(Shot, Soldier, Enemy))
        return 0.0;
    Item = Shot.GetSourceWeapon();
    if (Item == none)
        return 0.0;
    Weapon = X2WeaponTemplate(Item.GetMyTemplate());
    if (Weapon == none || Weapon.BaseDamage.Damage <= 0)
        return 0.0;
    Shots.AddItem(Shot);
    if (ReadAmbushMoveLane(Soldier, Enemy, Soldier.TileLocation, Shots, RemainingLOS, ProbeStatus) == none)
        return 0.0;
    return float(Weapon.BaseDamage.Damage) / float(Max(1, PointCost));
}

/** Search the existing bounded map positions for one safe blue path with a usable opening lane. */
private static function bool ChoosePreparationMove(XComGameState_Unit Soldier, XComGameState_Unit Opener,
    XComGameState_Unit Enemy, const out array<XComGameState_Ability> Shots, out array<TTile> Path,
    out int RemainingConcealmentChecks, out int RemainingLOS, out string Reason)
{
    local XGUnit Visualizer;
    local array<TTile> Tiles, CandidatePath, RoutePath;
    local array<StateObjectReference> VisibleEnemies;
    local array<float> MeleeThreatReaches, ThreatWeights;
    local XComGameState_Ability Shot;
    local TTile Tile;
    local int Index, Sample, SampleCount, ProbeStatus;
    local float Cost, Value, BestValue, CurrentSupport, CurrentRisk, CandidateRisk, Mobility;

    Path.Length = 0;
    Reason = "no_safe_lane";
    Visualizer = XGUnit(Soldier.GetVisualizer());
    if (Visualizer == none || Visualizer.m_kReachableTilesCache == none
        || Soldier.UnitSize != 1 || Enemy.UnitSize != 1 || RemainingConcealmentChecks <= 0)
    {
        Reason = "route_data_unavailable";
        return false;
    }
    Mobility = Visualizer.GetMobility();
    Visualizer.m_kReachableTilesCache.UpdateTileCacheIfNeeded();
    Visualizer.m_kReachableTilesCache.GetAllPathableTiles(Tiles, Mobility);
    if (class'APX_MissionPlanner'.static.ChooseRoutePrefix(Soldier, Visualizer, Opener.TileLocation, RoutePath))
        Tiles.InsertItem(0, RoutePath[RoutePath.Length - 1]);
    SampleCount = Min(Tiles.Length, Clamp(default.MaxCandidateTiles, 1, 128));
    BestValue = -10000.0;
    CurrentSupport = class'APX_MissionPlanner'.static.NearestSupportDistance(Soldier, Soldier.TileLocation);
    class'APX_MissionPlanner'.static.GetVisibleThreats(Soldier, VisibleEnemies);
    class'APX_MissionPlanner'.static.GetMeleeThreatReaches(Soldier, VisibleEnemies, MeleeThreatReaches);
    class'APX_MissionPlanner'.static.GetThreatWeights(Soldier, VisibleEnemies, ThreatWeights);
    CurrentRisk = class'APX_MissionPlanner'.static.ExposureRisk(
        Soldier, Soldier.TileLocation, VisibleEnemies, MeleeThreatReaches, ThreatWeights);
    for (Sample = 0; Sample < SampleCount; ++Sample)
    {
        Index = Sample * Max(0, Tiles.Length - 1) / Max(1, SampleCount - 1);
        Tile = Tiles[Index];
        Cost = Visualizer.m_kReachableTilesCache.GetPathCostToTile(Tile);
        if (Tile == Soldier.TileLocation || Cost <= 0.0 || Cost > Mobility
            || Tile.Z > Soldier.TileLocation.Z + 1
            || !class'APX_MissionPlanner'.static.IsSupportedAdvanceDestination(CurrentSupport,
                class'APX_MissionPlanner'.static.NearestSupportDistance(Soldier, Tile)))
            continue;
        CandidateRisk = class'APX_MissionPlanner'.static.ExposureRisk(
            Soldier, Tile, VisibleEnemies, MeleeThreatReaches, ThreatWeights);
        if (!PreparationRiskAllowed(CurrentRisk, CandidateRisk))
            continue;
        Shot = ReadAmbushMoveLane(Soldier, Enemy, Tile, Shots, RemainingLOS, ProbeStatus);
        if (ProbeStatus < 0)
        {
            Path.Length = 0;
            Reason = "route_los_unavailable";
            return false;
        }
        if (Shot == none)
            continue;
        Value = class'APX_MissionPlanner'.static.PositionScore(Soldier, Tile, Tile,
            true, VisibleEnemies, MeleeThreatReaches, ThreatWeights) - Cost * 0.25;
        if (Value <= BestValue)
            continue;
        if (RemainingConcealmentChecks <= 0)
        {
            Path.Length = 0;
            Reason = "route_safety_budget";
            return false;
        }
        CandidatePath.Length = 0;
        if (!Visualizer.m_kReachableTilesCache.BuildPathToTile(Tile, CandidatePath)
            || CandidatePath.Length < 2
            || class'APX_MissionPlanner'.static.ReadDetonationPathAP(
                Visualizer.m_kReachableTilesCache, CandidatePath, Mobility, 1) != 1
            || !PreparationPathIsSafe(Soldier, CandidatePath, RemainingConcealmentChecks))
            continue;
        BestValue = Value;
        Path = CandidatePath;
        Reason = "move:" $ Shot.GetMyTemplateName();
    }
    return Path.Length > 1;
}

/** Read whether another soldier's opening will expose this reaction shooter.
 * Match the squad reveal rule for individual concealment and active effects.
 * A confirmed retaining effect suffices. Unreadable effects otherwise leave the result unknown.
 */
private static function name ReadAmbushReactionConcealment(XComGameState_Unit Soldier)
{
    local StateObjectReference EffectRef;
    local XComGameState_Effect EffectState;
    local X2Effect_Persistent EffectTemplate;
    local bool bIncomplete;

    if (!Soldier.IsIndividuallyConcealed())
        return 'revealed';
    if (Soldier.AffectedByEffects.Length > 64)
        return 'unknown';
    foreach Soldier.AffectedByEffects(EffectRef)
    {
        EffectState = XComGameState_Effect(`XCOMHISTORY.GetGameStateForObjectID(EffectRef.ObjectID));
        if (EffectState == none)
        {
            bIncomplete = true;
            continue;
        }
        if (EffectState.bRemoved)
            continue;
        EffectTemplate = EffectState.GetX2Effect();
        if (EffectTemplate == none)
            bIncomplete = true;
        else if (EffectTemplate.RetainIndividualConcealment(EffectState, Soldier))
            return 'retained';
    }
    if (bIncomplete)
        return 'unknown';
    return 'revealed';
}

/** Describe exclusions separately from missing native previews. */
private static function string AmbushExclusion(XComGameState_Unit Soldier)
{
    if (!Soldier.IsAlive() || Soldier.bRemovedFromPlay)
        return "unavailable:removed_or_dead";
    if (Soldier.GetMyTemplate() == none)
        return "unknown:unit_template";
    if (Soldier.IsCivilian() || Soldier.GetMyTemplate().bIsCosmetic)
        return "unavailable:noncombatant";
    if (!Soldier.IsAbleToAct() || Soldier.IsIncapacitated())
        return "unavailable:disabled";
    return "";
}

/** Assess the whole opening once and propose at most one action for another soldier.
 * Retained individual concealment rules out a stock reaction, while native shots and support can still count.
 */
static function bool ChoosePreparation(int PlayerID, XComGameState_Unit Opener,
    out XComGameState_Unit PreparedUnit, out AvailableAction PreparedAction,
    out int PreparedTargetIndex, out array<TTile> PreparedPath, out float PreparedScore,
    bool bSquadOverwatchSafe, out int RemainingConcealmentChecks,
    AvailableAction OpeningAction, int OpeningTargetIndex, string OpenReason,
    int ReactionLimit, out int RemainingLOS, out string Evidence)
{
    local XComGameState_Unit Soldier, Enemy, ArmUnit, MoveUnit;
    local GameRulesCache_Unit Cache;
    local AvailableAction ArmAction, CandidateAction, EmptyAction;
    local array<XComGameState_Ability> MoveShots;
    local int HistoryIndex, SelfIndex, PointCost, ArmIndex, Available, Ready, Unknown, Armed, Armable, Index;
    local string Details, Role, MoveReason;
    local name ReactionReveal;
    local bool bCanReact, bCanArm;

    PreparedUnit = none;
    PreparedAction = EmptyAction;
    PreparedTargetIndex = INDEX_NONE;
    PreparedPath.Length = 0;
    PreparedScore = -10000.0;
    Evidence = "available=0 ready=0 outcome=opening_data_unavailable";
    if (Opener == none || `XCOMHISTORY == none || `TACTICALRULES == none)
        return false;
    HistoryIndex = `XCOMHISTORY.GetCurrentHistoryIndex();
    Enemy = ReadAmbushTarget(Opener, OpeningAction, OpeningTargetIndex);
    if (Enemy == none)
        return false;
    Available = 1;
    Ready = 1;
    Details = "unit=" $ Opener.ObjectID $ ":opener";
    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Soldier)
    {
        if (Soldier.GetAssociatedPlayerID() != PlayerID || Soldier.GetTeam() != eTeam_XCom
            || Soldier.ObjectID == Opener.ObjectID)
            continue;
        Role = AmbushExclusion(Soldier);
        ReactionReveal = 'not_checked';
        if (Role == "")
        {
            ReactionReveal = ReadAmbushReactionConcealment(Soldier);
            bCanReact = ReactionReveal == 'revealed';
            bCanArm = bSquadOverwatchSafe && bCanReact;
            if (bCanReact && HasReadyOpeningOverwatch(Soldier, Enemy))
                Role = "reaction_reserved";
            else if (bCanReact && Soldier.NumAllReserveActionPoints() > 0 && Soldier.NumActionPoints() == 0)
                Role = "unavailable:reserve_without_lane";
            else if (!`TACTICALRULES.GetGameRulesCache_Unit(Soldier.GetReference(), Cache)
                || Cache.UnitObjectRef.ObjectID != Soldier.ObjectID || Cache.LastUpdateHistoryIndex != HistoryIndex
                || Cache.AvailableActions.Length > 128)
                Role = "unknown:action_cache";
            else
            {
                Role = ReadAmbushCurrentRole(Soldier, Opener, Enemy, Cache);
                if (Role == "" && bCanArm && Soldier.NumAllReserveActionPoints() == 0
                    && !class'APX_HazardKnowledge'.static.HasBlockingHazard(Soldier, Soldier.TileLocation)
                    && FindOverwatch(Soldier, CandidateAction, SelfIndex, PointCost, Enemy))
                {
                    Role = "arm_available";
                    ++Armable;
                    if (OpenReason == "" && ArmUnit == none)
                    {
                        ArmUnit = Soldier;
                        ArmAction = CandidateAction;
                        ArmIndex = SelfIndex;
                    }
                }
                if (Role == "")
                {
                    Role = "no_legal_role";
                    if (Soldier.NumActionPoints() == 0)
                        Role = "unavailable:ap_spent";
                    if (OpenReason == "" && MoveUnit == none && Soldier.NumAllReserveActionPoints() == 0
                        && Soldier.NumActionPoints() >= 2 && class'APX_MissionPlanner'.static.HasLegalMove(Soldier))
                    {
                        CollectAmbushMoveShots(Soldier, Enemy, Cache, bCanArm, MoveShots, Role);
                        if (MoveShots.Length > 0)
                            MoveUnit = Soldier;
                    }
                }
                else if (Role != "arm_available")
                    ++Ready;
            }
            if (Role == "reaction_reserved")
            {
                ++Ready;
                ++Armed;
            }
            if (Role != "unknown:action_cache" && Role != "unavailable:ap_spent"
                && Role != "unavailable:reserve_without_lane")
                ++Available;
        }
        if (Role == "unknown:unit_template" || Role == "unknown:action_cache" || ReactionReveal == 'unknown')
            ++Unknown;
        Details = Details @ "unit=" $ Soldier.ObjectID $ ":" $ Role;
        if (ReactionReveal == 'retained')
            Details = Details @ "reaction=" $ Soldier.ObjectID $ ":concealment_retained";
        else if (ReactionReveal == 'unknown')
            Details = Details @ "reaction=" $ Soldier.ObjectID $ ":concealment_unknown";
    }
    Evidence = "target=" $ Enemy.ObjectID @ "available=" $ Available @ "ready=" $ Ready
        @ "unknown=" $ Unknown @ "reserved=" $ Armed @ "armable=" $ Armable @ Details @ "outcome=";
    if (OpenReason != "" || Unknown > 0 || `XCOMHISTORY.GetCurrentHistoryIndex() != HistoryIndex)
    {
        if (OpenReason == "")
            OpenReason = "incomplete";
        Evidence $= OpenReason;
        return false;
    }
    if (ReactionLimit >= 0 && Armed >= ReactionLimit)
    {
        ArmUnit = none;
        for (Index = MoveShots.Length - 1; Index >= 0; --Index)
        {
            if (!IsAmbushDirectShot(MoveShots[Index].GetMyTemplateName()))
                MoveShots.Remove(Index, 1);
        }
        if (MoveShots.Length == 0)
        {
            Evidence $= "patrol_reaction_limit";
            return false;
        }
    }
    if (ArmUnit != none)
    {
        PreparedUnit = ArmUnit;
        PreparedAction = ArmAction;
        PreparedTargetIndex = ArmIndex;
        PreparedScore = 25.0;
        Evidence $= "arm:" $ ArmUnit.ObjectID;
        return true;
    }
    if (MoveUnit == none)
    {
        Evidence $= "no_gain";
        return false;
    }
    if (!ChoosePreparationMove(MoveUnit, Opener, Enemy, MoveShots, PreparedPath,
        RemainingConcealmentChecks, RemainingLOS, MoveReason)
        || `XCOMHISTORY.GetCurrentHistoryIndex() != HistoryIndex)
    {
        PreparedPath.Length = 0;
        Evidence $= "opening" @ "move_unit=" $ MoveUnit.ObjectID @ "move_reason=" $ MoveReason;
        return false;
    }
    PreparedUnit = MoveUnit;
    PreparedScore = 30.0;
    Evidence $= "move:" $ MoveUnit.ObjectID @ "move_role=" $ MoveReason;
    return true;
}
