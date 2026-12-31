// Tactical mission actions use the normal rules cache; never complete objectives by force.
class APX_MissionPlanner extends Object
    config(AutoplayXCom2)
    dependson(X2GameRuleset, X2TacticalGameRulesetDataStructures, XComWorldData,
        X2GameRulesetVisibilityDataStructures, XGTacticalGameCoreNativeBase);

var config int MaxCandidateTiles;
var config float PreferredCombatRangeTiles;
var config float MinimumPositionGain;
var config float SquadSupportDistance;
var config float SquadSeparationTiles;
// Sampled formation risk, not the exact radius/legality of an enemy ability.
var config float SquadAreaRiskRadiusTiles;
var config float SquadAreaRiskWeight;
// Only the BerserkerMP SabotageTransmitter challenge uses this policy.
var config bool PrioritizeBerserkerSabotage;

// UnrealScript cannot pass a bit-packed bool as an out parameter. Carry the
// related result fields in one value whose structure can be passed by reference.
struct MissionGoal
{
    var TTile Tile;
    var float Value;
    var bool bCombat;
    var bool bFound;
    var bool bImmediateThreats;
    var bool bBerserkerSabotageGoal;
    var bool bRangedFocusGoal;
    var bool bSweepControlSourceGoal;
    var string BerserkerSabotageGoalSource;
};

/** Local to one soldier and scan. Two different markers can yield the
 * same endpoint. Keep failed attempts and the first verified blue path.
 */
struct CivilianPathMemo
{
    var array<TTile> Checked;
    var array<TTile> SafePath;
    var float ExtraRisk;
};

/** Longest recognized melee option for one contact in this exit search.
 * Distances are in tiles, movement cost in native mobility units and hit in HP.
 */
struct PoisonMeleeProfile
{
    var TTile Origin;
    var X2ReachableTilesCache Cache;
    var float ReachTiles;
    var float StrikeTiles;
    var float MoveBudget;
    var float NominalHit;
};

/** Evidence for the largest incremental melee penalty on one destination. */
struct PoisonExitRisk
{
    var string Basis;
    var float Penalty;
    var float Hit;
    var float MoveCost;
    var float Budget;
    var float Distance;
    var float Reach;
};

/** Internal bounded endpoint sample: native path remains to be verified. */
struct LocalRouteCandidate
{
    var TTile Destination;
    var float PositionValue;
    var float Risk;
    var bool bRally;
};

/** One distinct advancing tile in the current repeated Overwatch decision.
 * PositionValue is progress in tiles. Squad is the cached formation score. */
struct RepeatStep
{
    var TTile Destination;
    var float PositionValue, Squad;
    var bool bScored;
    var string Outcome;
};

/** First failed endpoint check per sampled slot for one soldier. The
 * short subset contains at most two labels, in sample evaluation order.
 */
struct SweepEndpointCounts
{
    var int Repeated, Origin, LowProgress, Blocked, Unreachable, UnknownTile;
    var int Unsupported, Separated, Hazard, Explosion, Delayed, BadCost, Exposed, LowGain;
    var int ConfirmedDelay;
    var string ShortEnds;
};

/** Per-soldier short entries within the existing Sweep sample. Outcome
 * follows the last attempted short path, or its furthest completed stage.
 */
struct SweepShortTrace
{
    var array<TTile> Tiles;
    var float CostLimit;
    var int Probes;
    var string Outcome;
    var string EndpointSummary;
    // Positive hazards and completeness belong to this soldier only.
    var int UnsafeEnds, UnsafePaths, Ranked;
    var bool bIncomplete;
    var array<LocalRouteCandidate> Steps;
    var TTile Origin;
    var string StepOutcome;
};

/** One soldier, one controller call. Keep the authorized snapshot and
 * spare endpoints only until the squad has tried its ordinary routes.
 * These fields never enter game history or cross a decision boundary.
 */
struct SweepTrial
{
    var array<StateObjectReference> Enemies;
    var array<float> Reaches, Weights;
    var array<TTile> Bounds;
    var SweepShortTrace Trace;
    var string Query, LocalReason;
};
var private SweepTrial Trial;
var int SweepSampled, SweepProbed;
var string SweepOutcome;

/** First tile check to fail, counted once for an endpoint or for an intermediate step. */
struct SabotageStepRejections
{
    var int UnknownTile;
    var int Hazard;
    var int Support;
    var int Exposure;
};

/** One soldier's first-failure counts over the candidate blue paths in one recovery scan. */
struct SabotagePathRejections
{
    var int Unreachable;
    var int Cost;
    var int Geometry;
    var SabotageStepRejections Endpoint;
    var SabotageStepRejections Step;
};

// A component marks an actual mission unit (VIP/captive), rather than every civilian.
static function bool HasObjectiveInfo(XComGameState_BaseObject StateObject)
{
    local array<XComGameState_BaseObject> Components;
    local int Index;

    if (StateObject == none)
        return false;
    StateObject.GetAllComponentObjects(Components);
    for (Index = 0; Index < Components.Length; ++Index)
    {
        if (XComGameState_ObjectiveInfo(Components[Index]) != none)
            return true;
    }
    return false;
}

static function bool IsUnfinishedObject(XComGameState_InteractiveObject ObjectState)
{
    return ObjectState != none && ObjectState.IsEnabled && !ObjectState.bBroken
        && !ObjectState.bRemovedFromPlay && !ObjectState.bHasBeenHacked
        && (ObjectState.MaxInteractionCount < 0
            || ObjectState.InteractionCount < ObjectState.MaxInteractionCount);
}

/**
 * The v50 NeutralizeFieldCommander replay proves this specific Sweep veto.
 * Tactical flags alone do not describe mission victory: stock Sabotage
 * (Alien Facility) may succeed by extraction after DestroyFacility.
 * Inspect the current definition and completion bit, not UI labels.
 * Native abort, missing Sweep or a non-required Sweep add no new veto.
 */
static function bool HasPendingRequiredCommanderSweep(XComGameState_BattleData BattleData)
{
    local int Index;

    if (BattleData == none || BattleData.bMissionAborted
        || BattleData.MapData.ActiveMission.sType != "NeutralizeFieldCommander")
        return false;
    for (Index = 0; Index < BattleData.MapData.ActiveMission.MissionObjectives.Length; ++Index)
    {
        if (BattleData.MapData.ActiveMission.MissionObjectives[Index].ObjectiveName == 'Sweep'
            && BattleData.MapData.ActiveMission.MissionObjectives[Index].bIsTacticalObjective
            && !BattleData.MapData.ActiveMission.MissionObjectives[Index].bCompleted)
            return true;
    }
    return false;
}

/**
 * Preserve the original nonempty, completed strategy-objective gate for
 * every mission. Add only the verified Commander Sweep veto. In particular
 * this does not generalize to other tactical flags or authorize ExtractAll.
 */
static function name SquadEvacuationReason(XComGameState_BattleData BattleData)
{
    local int Index;
    local bool bHasStrategyObjective;

    if (BattleData == none)
        return 'missing_battle_data';
    bHasStrategyObjective = false;
    for (Index = 0; Index < BattleData.MapData.ActiveMission.MissionObjectives.Length; ++Index)
    {
        if (BattleData.MapData.ActiveMission.MissionObjectives[Index].bIsStrategyObjective)
        {
            bHasStrategyObjective = true;
            break;
        }
    }
    if (!bHasStrategyObjective)
        return 'no_strategy_objective';
    if (!BattleData.AllStrategyObjectivesCompleted())
        return 'strategy_objective_pending';
    if (HasPendingRequiredCommanderSweep(BattleData))
        return 'required_tactical_objective_pending';
    return 'allowed';
}

/**
 * Preserve the existing rescue exception: controlled civilians and a unit
 * currently carrying an objective unit may extract while Sweep remains open.
 * Resolve the actual carry effect's source; a different carrier or ordinary
 * casualty is not this exception. Native actions and path checks still apply.
 */
static function bool IsRescueEvacuation(XComGameState_Unit UnitState)
{
    local XComGameState_Unit CarriedUnit;
    local XComGameState_Effect CarryEffect;

    if (UnitState == none || `XCOMHISTORY == none)
        return false;
    if (UnitState.IsCivilian() && UnitState.GetTeam() == eTeam_XCom)
        return true;
    if (UnitState.IsUnitAffectedByEffectName(class'X2Ability_CarryUnit'.default.CarryUnitEffectName))
    {
        foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', CarriedUnit)
        {
            CarryEffect = CarriedUnit.GetUnitAffectedByEffectState(class'X2AbilityTemplateManager'.default.BeingCarriedEffectName);
            if (CarryEffect != none
                && CarryEffect.ApplyEffectParameters.SourceStateObjectRef.ObjectID == UnitState.ObjectID
                && HasObjectiveInfo(CarriedUnit))
                return true;
        }
    }
    return false;
}

/**
 * Revalidate ONLY the new Commander Sweep veto at the automatic action
 * boundary. Preserve other missions' prior native action eligibility.
 * Rescue units and explicit native abort retain their previous behavior.
 */
static function bool IsRequiredSweepEvacuationBlocked(XComGameState_Unit UnitState)
{
    local XComGameState_BattleData BattleData;

    if (UnitState == none || `XCOMHISTORY == none)
        return false;
    BattleData = XComGameState_BattleData(`XCOMHISTORY.GetSingleGameStateObjectForClass(class'XComGameState_BattleData', true));
    return HasPendingRequiredCommanderSweep(BattleData) && !IsRescueEvacuation(UnitState);
}

/**
 * Shared policy for ordinary evacuation movement and interaction selection.
 * A flare is preparation, not permission. Other missions retain the old gate.
 */
static function bool ShouldEvacuate(XComGameState_Unit UnitState)
{
    local XComGameState_BattleData BattleData;

    if (UnitState == none || `XCOMHISTORY == none)
        return false;
    if (IsRescueEvacuation(UnitState))
        return true;
    BattleData = XComGameState_BattleData(`XCOMHISTORY.GetSingleGameStateObjectForClass(class'XComGameState_BattleData', true));
    return SquadEvacuationReason(BattleData) == 'allowed';
}

static function bool IsObjectiveAbility(name AbilityName)
{
    switch (AbilityName)
    {
    case 'Interact_PlantBomb':
    case 'Interact_TakeVial':
    case 'Interact_StasisTube':
    case 'Interact_SweaterTube':
    case 'Interact_MarkSupplyCrate':
    case 'Interact_ActivateAscensionGate':
    case 'Hack_Workstation':
    case 'Hack_ObjectiveChest':
    case 'Hack_Scan':
    case 'GatherEvidence':
    case 'PlantExplosiveMissionDevice':
        return true;
    }
    return false;
}

// Loot never justifies postponing an owned soldier's bleeding-out emergency.
static function bool HasBleedingSquadmate(XComGameState_Unit UnitState)
{
    local XComGameState_Unit Friendly;

    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Friendly)
    {
        if (Friendly.IsAlive() && !Friendly.bRemovedFromPlay
            && Friendly.GetTeam() == eTeam_XCom && !Friendly.GetMyTemplate().bIsCosmetic
            && Friendly.GetAssociatedPlayerID() == UnitState.GetAssociatedPlayerID()
            && Friendly.IsBleedingOut())
            return true;
    }
    return false;
}

// Read the installed native ability, including its actual configured range.
// Unsupported/modded costs or targeting styles do not grant a free pickup.
static function XComGameState_Ability GetReadyLootAbility(XComGameState_Unit UnitState,
    out float LootRange)
{
    local StateObjectReference AbilityRef;
    local XComGameState_Ability Ability;
    local X2AbilityTemplate Template;
    local X2Condition Condition;
    local X2Condition_Lootable LootCondition;

    LootRange = 0.0;
    if (UnitState == none || !UnitState.IsAbleToAct() || UnitState.bRemovedFromPlay
        || UnitState.GetTeam() != eTeam_XCom || UnitState.IsCivilian()
        || UnitState.GetMyTemplate().bIsCosmetic)
        return none;
    AbilityRef = UnitState.FindAbility('Loot');
    Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(AbilityRef.ObjectID));
    if (Ability == none || Ability.OwnerStateObject.ObjectID != UnitState.ObjectID)
        return none;
    Template = Ability.GetMyTemplate();
    if (Template == none || Template.Hostility != eHostility_Neutral
        || Template.AbilityCosts.Length != 0 || !Ability.IsAbilityInputTriggered()
        || Ability.IsAbilityFreeAiming() || Template.AbilityTargetStyle == none
        || Template.AbilityTargetStyle.Class != class'X2AbilityTarget_Single'
        || Template.AbilityMultiTargetStyle == none
        || Template.AbilityMultiTargetStyle.Class != class'X2AbilityMultiTarget_Loot'
        || Ability.CanActivateAbility(UnitState) != 'AA_Success')
        return none;
    foreach Template.AbilityTargetConditions(Condition)
    {
        LootCondition = X2Condition_Lootable(Condition);
        if (LootCondition != none && LootCondition.bRestrictRange
            && LootCondition.LootableRange > 0)
        {
            LootRange = LootCondition.LootableRange;
            return Ability;
        }
    }
    return none;
}

// The rules cache supplies the legal target; activating native Loot acquires
// all eligible nearby items. There is no inventory mutation or pickup dialog.
static function bool ChooseLootInteraction(XComGameState_Unit UnitState,
    out AvailableAction Action, out int TargetIndex, out float Score)
{
    local XComGameState_Ability LootAbility;
    local XComGameState_BaseObject TargetObject;
    local Lootable LootObject;
    local GameRulesCache_Unit UnitCache;
    local AvailableAction Candidate;
    local int ActionIndex, Index;
    local float LootRange;

    Score = 0.0;
    TargetIndex = INDEX_NONE;
    LootAbility = GetReadyLootAbility(UnitState, LootRange);
    if (LootAbility == none || HasBleedingSquadmate(UnitState) || ShouldEvacuate(UnitState)
        || !`TACTICALRULES.GetGameRulesCache_Unit(UnitState.GetReference(), UnitCache))
        return false;
    for (ActionIndex = 0; ActionIndex < UnitCache.AvailableActions.Length; ++ActionIndex)
    {
        Candidate = UnitCache.AvailableActions[ActionIndex];
        if (Candidate.AbilityObjectRef.ObjectID != LootAbility.ObjectID
            || Candidate.AvailableCode != 'AA_Success' || !Candidate.bInputTriggered
            || Candidate.bFreeAim)
            continue;
        for (Index = 0; Index < Candidate.AvailableTargets.Length; ++Index)
        {
            TargetObject = `XCOMHISTORY.GetGameStateForObjectID(
                Candidate.AvailableTargets[Index].PrimaryTarget.ObjectID);
            LootObject = Lootable(TargetObject);
            if (TargetObject == none || TargetObject.bRemoved || LootObject == none
                || !LootObject.HasAvailableLoot()
                || !LootObject.HasAvailableLootForLooter(UnitState.GetReference()))
                continue;
            Action = Candidate;
            TargetIndex = Index;
            Score = 245.0;
            return true;
        }
    }
    return false;
}

static function bool HasActiveMissionDeadline()
{
    local XComGameState_UITimer TimerState;

    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_UITimer', TimerState)
    {
        // Do not infer timer semantics from its label or invent remaining turns.
        if (!TimerState.bRemoved && TimerState.IsTimer && TimerState.ShouldShow
            && !TimerState.IsSuspended())
            return true;
    }
    return false;
}

static function bool IsLootRouteAllowed(bool bThreats, bool bBleeding,
    bool bEvacuating, bool bReadyObjective, bool bMissionDeadline, int StandardAP)
{
    return !bThreats && !bBleeding && !bEvacuating && !bReadyObjective
        && !bMissionDeadline && StandardAP >= 2;
}

static function bool LootRouteMakesProgress(bool bHasMissionGoal,
    float CurrentGoalDistance, float DestinationGoalDistance)
{
    return !bHasMissionGoal || DestinationGoalDistance <= CurrentGoalDistance;
}

// Distant enemy pursuit is not a mission objective that can veto a safe pickup.
static function bool IsMissionTravelGoal(bool bFound, bool bCombat)
{
    return bFound && !bCombat;
}

static function float ScoreLootMove(float PathCost, int ExpirationTurns,
    bool bHasMissionGoal)
{
    local float Value;

    Value = 24.0;
    if (bHasMissionGoal)
        Value = 36.0;
    // Only the drop's real native expiry affects urgency; no synthetic timer.
    return Value + float(Clamp(3 - ExpirationTurns, 0, 2))
        - FMin(3.0, FMax(0.0, PathCost) * 0.1);
}

// Propose a short, known safe approach. EndOfMoveLoot and the refreshed rules
// cache remain authoritative: a proposed tile is never a relocated live unit.
static function bool ChooseLootMove(XComGameState_Unit UnitState,
    out array<TTile> Path, out float Score,
    optional out int RemainingConcealmentChecks)
{
    local XComGameState_LootDrop Drop;
    local XComGameState_Ability LootAbility;
    local XGUnit Visualizer;
    local MissionGoal Goal;
    local array<StateObjectReference> VisibleEnemies;
    local array<TTile> Tiles, CandidatePath;
    local AvailableAction Interaction;
    local GameRulesCache_VisibilityInfo Visibility;
    local TTile Tile, LootTile, ClosestTile;
    local vector LootLocation, CandidateLocation;
    local int TargetIndex, StandardAP, Sample, SampleCount, TileIndex, NeighborIndex, Drops;
    local float LootRange, InteractionScore, StartGoalDistance, Cost, Value, StartSupport;
    local bool bReadyObjective, bHasMissionGoal;

    Path.Length = 0;
    Score = 0.0;
    LootAbility = GetReadyLootAbility(UnitState, LootRange);
    if (LootAbility == none || !HasLegalMove(UnitState))
        return false;
    StandardAP = UnitState.NumActionPoints(class'X2CharacterTemplateManager'.default.StandardActionPoint);
    bReadyObjective = ChooseInteraction(UnitState, Interaction, TargetIndex, InteractionScore);
    GetImmediateThreats(UnitState, VisibleEnemies);
    if (!IsLootRouteAllowed(VisibleEnemies.Length > 0, HasBleedingSquadmate(UnitState),
        ShouldEvacuate(UnitState), bReadyObjective, HasActiveMissionDeadline(), StandardAP))
        return false;
    FindGoal(UnitState, Goal, VisibleEnemies);
    bHasMissionGoal = IsMissionTravelGoal(Goal.bFound, Goal.bCombat);
    StartGoalDistance = TileDistance(UnitState.TileLocation, Goal.Tile);
    StartSupport = NearestSupportDistance(UnitState, UnitState.TileLocation);
    Visualizer = XGUnit(UnitState.GetVisualizer());
    if (Visualizer == none || Visualizer.m_kReachableTilesCache == none)
        return false;
    Visualizer.m_kReachableTilesCache.UpdateTileCacheIfNeeded();
    Visualizer.m_kReachableTilesCache.GetAllPathableTiles(Tiles, Visualizer.GetMobility());
    if (Tiles.Length == 0)
        return false;
    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_LootDrop', Drop)
    {
        LootTile = Drop.GetLootLocation();
        if (Drop.bRemoved || Drop.LootExpirationTurnsRemaining <= 0
            || !class'X2TacticalVisibilityHelpers'.static.CanSquadSeeLocation(
                UnitState.ControllingPlayer.ObjectID, LootTile)
            || !Drop.HasAvailableLoot() || !Drop.HasNonPsiLoot()
            || !Drop.HasAvailableLootForLooter(UnitState.GetReference()))
            continue;
        if (++Drops > 32)
            break;
        LootLocation = `XWORLD.GetPositionFromTileCoordinates(LootTile);
        ClosestTile = Visualizer.m_kReachableTilesCache.GetClosestReachableDestination(LootTile);
        SampleCount = Min(Tiles.Length + 9, Clamp(default.MaxCandidateTiles, 1, 96));
        for (Sample = 0; Sample < SampleCount; ++Sample)
        {
            if (Sample == 0)
                Tile = ClosestTile;
            else if (Sample < 9)
            {
                NeighborIndex = Sample - 1;
                if (NeighborIndex >= 4)
                    ++NeighborIndex;
                Tile = LootTile;
                Tile.X += NeighborIndex % 3 - 1;
                Tile.Y += NeighborIndex / 3 - 1;
            }
            else
            {
                TileIndex = (Sample - 9) * Max(0, Tiles.Length - 1) / Max(1, SampleCount - 10);
                Tile = Tiles[TileIndex];
            }
            Cost = Visualizer.m_kReachableTilesCache.GetPathCostToTile(Tile);
            if (Tile == UnitState.TileLocation || Cost < 0.0 || Cost > Visualizer.GetMobility()
                || !LootRouteMakesProgress(bHasMissionGoal, StartGoalDistance, TileDistance(Tile, Goal.Tile))
                || !IsSupportedAdvanceDestination(StartSupport, NearestSupportDistance(UnitState, Tile)))
                continue;
            CandidateLocation = `XWORLD.GetPositionFromTileCoordinates(Tile);
            // X2Condition_Lootable rejects Distance >= LootableRange.
            if (VSizeSq(CandidateLocation - LootLocation) >= Square(LootRange)
                || !`XWORLD.CanSeeTileToTile(Tile, LootTile, Visibility))
                continue;
            Value = ScoreLootMove(Cost, Drop.LootExpirationTurnsRemaining, bHasMissionGoal);
            if (Value <= Score)
                continue;
            CandidatePath.Length = 0;
            if (!Visualizer.m_kReachableTilesCache.BuildPathToTile(Tile, CandidatePath)
                || !class'APX_SquadPlanner'.static.PreparationPathIsSafe(
                    UnitState, CandidatePath, RemainingConcealmentChecks))
                continue;
            Path = CandidatePath;
            Score = Value;
        }
    }
    return Path.Length > 1;
}

static function bool ChooseInteraction(XComGameState_Unit UnitState,
    out AvailableAction Action, out int TargetIndex, out float Score)
{
    local GameRulesCache_Unit UnitCache;
    local AvailableAction Candidate;
    local XComGameState_Ability AbilityState;
    local XComGameState_InteractiveObject ObjectState;
    local XComGameState_Unit TargetUnit;
    local name AbilityName;
    local int ActionIndex, Index;
    local float CandidateScore;

    Score = 0;
    TargetIndex = INDEX_NONE;
    if (!`TACTICALRULES.GetGameRulesCache_Unit(UnitState.GetReference(), UnitCache))
        return false;

    for (ActionIndex = 0; ActionIndex < UnitCache.AvailableActions.Length; ++ActionIndex)
    {
        Candidate = UnitCache.AvailableActions[ActionIndex];
        if (Candidate.AvailableCode != 'AA_Success' || !Candidate.bInputTriggered
            || Candidate.bFreeAim)
            continue;
        AbilityState = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Candidate.AbilityObjectRef.ObjectID));
        if (AbilityState == none)
            continue;
        AbilityName = AbilityState.GetMyTemplateName();

        if (AbilityName == 'Evac')
        {
            // Do not let a blocked evacuation fall through to generic interaction scoring.
            if (!ShouldEvacuate(UnitState))
                continue;
            Action = Candidate;
            TargetIndex = Candidate.AvailableTargets.Length > 0 ? 0 : INDEX_NONE;
            Score = 300;
            return true;
        }

        for (Index = 0; Index < Candidate.AvailableTargets.Length; ++Index)
        {
            CandidateScore = 0;
            ObjectState = XComGameState_InteractiveObject(`XCOMHISTORY.GetGameStateForObjectID(Candidate.AvailableTargets[Index].PrimaryTarget.ObjectID));
            TargetUnit = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Candidate.AvailableTargets[Index].PrimaryTarget.ObjectID));

            if (IsObjectiveAbility(AbilityName))
                CandidateScore = 200;
            else if ((AbilityName == 'Interact' || AbilityName == 'Interact_OpenChest'
                || AbilityName == 'Hack' || AbilityName == 'Hack_Chest')
                && IsUnfinishedObject(ObjectState) && ObjectState.GetRequiresObjectiveGlint())
                CandidateScore = 190;
            // The SDK's Knockout condition permits civilians generally; an
            // objective component alone does not distinguish a captive from a
            // friendly/neutral rescue VIP. Capture only the hostile VIP type.
            else if (AbilityName == 'Knockout' && TargetUnit != none
                && TargetUnit.GetMyTemplateName() == 'HostileVIPCivilian'
                && HasObjectiveInfo(TargetUnit))
                CandidateScore = 230;
            else if (AbilityName == 'CarryUnit' && TargetUnit != none
                && !TargetUnit.bRemovedFromPlay && HasObjectiveInfo(TargetUnit))
                CandidateScore = 240;
            else if (AbilityName == 'CarryUnit' && TargetUnit != none
                && UnitState.IsFriendlyUnit(TargetUnit) && TargetUnit.IsBleedingOut()
                && class'XComGameState_EvacZone'.static.GetEvacZone(eTeam_XCom) != none)
            {
                CandidateScore = 220;
                if (class'APX_MedicalApproach'.static.EvacReach(UnitState) == "inside")
                    CandidateScore = 245;
            }

            if (CandidateScore > Score)
            {
                Score = CandidateScore;
                Action = Candidate;
                TargetIndex = Index;
            }
        }
    }
    return Score > 0;
}

static function float TileDistance(TTile First, TTile Second)
{
    local vector Delta;
    Delta.X = First.X - Second.X;
    Delta.Y = First.Y - Second.Y;
    Delta.Z = (First.Z - Second.Z) * 0.5;
    return VSize(Delta);
}

static function ConsiderGoal(XComGameState_Unit UnitState, TTile CandidateTile,
    float Priority, bool bCombat, out MissionGoal Goal)
{
    local float Value;
    Value = Priority - TileDistance(UnitState.TileLocation, CandidateTile) * 0.25;
    if (!Goal.bFound || Value > Goal.Value)
    {
        Goal.Tile = CandidateTile;
        Goal.Value = Value;
        Goal.bCombat = bCombat;
        Goal.bFound = true;
    }
}

static function bool ShouldPursueKnownEnemies(bool bFullIntel,
    bool bFoundMissionGoal, int KnownEnemyCount)
{
    return bFullIntel && !bFoundMissionGoal && KnownEnemyCount > 0;
}

// Mission-first policy is limited to the melee-only Berserker challenge.
// A visible threat still participates in movement risk and legal attacks.
// No change to other soldier templates or mission categories.
static function bool ShouldPrioritizeBerserkerSabotage(bool bEnabled,
    bool bBerserker, bool bSabotageMission, bool bObjectiveComplete)
{
    return bEnabled && bBerserker && bSabotageMission && !bObjectiveComplete;
}

/** Resolve a movement goal for either X4 mission from the native interaction or public map marker.
 * NativeGoalStatus distinguishes a verified anchor (>0), unknown geometry (0) and a consumed object (<0).
 * GoalSource records the evidence used. VerifiedPath exposes the same native trace used to verify
 * the exact anchor, or stays empty for a marker. Only a fresh native ability scan can authorize planting.
 */
static function bool FindBerserkerSabotageGoal(XComGameState_Unit UnitState,
    XComGameState_BattleData BattleData, out TTile GoalTile,
    out string GoalSource, optional out int NativeGoalStatus,
    optional out array<TTile> VerifiedPath)
{
    local TTile NativeGoalTile, MarkerTile;
    local string NativeGoalReason;

    GoalSource = "none";
    NativeGoalStatus = 0;
    VerifiedPath.Length = 0;
    if (UnitState == none || BattleData == none || `XWORLD == none)
        return false;
    NativeGoalStatus = class'APX_PlantInteractionKnowledge'.static.FindInteractionGoal(
        UnitState, NativeGoalTile, NativeGoalReason, VerifiedPath);
    GoalSource = NativeGoalReason;
    if (NativeGoalStatus > 0)
    {
        GoalTile = NativeGoalTile;
        return true;
    }
    // Do not march back to a marker after the genuine one-shot plant object
    // was used, even when a mission variant omitted strategy objective flags.
    if (NativeGoalStatus < 0)
        return false;
    if (VSizeSq(BattleData.MapData.ObjectiveLocation) > 1.0)
    {
        MarkerTile = `XWORLD.GetTileCoordinatesFromPosition(
            BattleData.MapData.ObjectiveLocation);
        if (!`XWORLD.IsTileOutOfRange(MarkerTile))
        {
            GoalTile = MarkerTile;
            GoalSource = "mission_marker_unverified:" $ NativeGoalReason;
            return true;
        }
    }
    return false;
}

// Shared by the objective prefix and every local fallback candidate.
static function bool IsBerserkerObjectiveRiskAllowed(float HealthFraction,
    float CurrentRisk, float DestinationRisk)
{
    local float ExtraRisk;

    ExtraRisk = FMax(0.0, DestinationRisk - CurrentRisk);
    return ExtraRisk <= 75.0 && (HealthFraction >= 0.35 || ExtraRisk <= 12.0);
}

// Larger mission progress utility lets a healthy melee squad stop retreating
// in circles; the native path, hazards and unit cohesion remain authoritative.
static function float ScoreBerserkerObjectiveRoute(int PathTiles,
    float HealthFraction, float CurrentRisk, float DestinationRisk)
{
    local float ExtraRisk;

    if (PathTiles < 2)
        return -10000.0;
    if (!IsBerserkerObjectiveRiskAllowed(HealthFraction, CurrentRisk, DestinationRisk))
        return -10000.0;
    ExtraRisk = FMax(0.0, DestinationRisk - CurrentRisk);
    return 43.0 + FMin(14.0, float(PathTiles - 1) * 2.0)
        - ExtraRisk * 0.25;
}

// Only the Berserker objective branch invokes this extra threat sample.
// Ordinary movement does not duplicate the existing one-per-candidate-list
// weapon and melee-range collection, avoiding a performance regression.
static function float ScoreBerserkerObjectivePath(
    XComGameState_Unit UnitState, const out array<TTile> Path,
    const out array<StateObjectReference> VisibleEnemies, TTile GoalTile,
    string GoalSource)
{
    local array<float> Reaches, Weights;
    local float CurrentRisk, CandidateRisk, HealthFraction, Score;

    if (UnitState == none || Path.Length < 2)
        return -10000.0;
    GetMeleeThreatReaches(UnitState, VisibleEnemies, Reaches);
    GetThreatWeights(UnitState, VisibleEnemies, Weights);
    CurrentRisk = ExposureRisk(UnitState, UnitState.TileLocation,
        VisibleEnemies, Reaches, Weights);
    CandidateRisk = ExposureRisk(UnitState, Path[Path.Length - 1],
        VisibleEnemies, Reaches, Weights);
    HealthFraction = UnitState.GetCurrentStat(eStat_HP)
        / FMax(1.0, UnitState.GetMaxStat(eStat_HP));
    Score = ScoreBerserkerObjectiveRoute(Path.Length, HealthFraction,
        CurrentRisk, CandidateRisk);
    `log("Berserker sabotage route|unit=" $ UnitState.ObjectID
        $ "|source=" $ GoalSource
        $ "|goal_x=" $ GoalTile.X $ "|goal_y=" $ GoalTile.Y
        $ "|goal_z=" $ GoalTile.Z
        $ "|distance_before=" $ TileDistance(UnitState.TileLocation, GoalTile)
        $ "|distance_after=" $ TileDistance(Path[Path.Length - 1], GoalTile)
        $ "|end_x="
        $ Path[Path.Length - 1].X $ "|end_y=" $ Path[Path.Length - 1].Y
        $ "|score=" $ Score $ "|current_risk=" $ CurrentRisk
        $ "|candidate_risk=" $ CandidateRisk, true, 'AutoplayXCom2');
    return Score;
}

// Gate the post-clear Gatecrasher/X4 approach by real mission state.
// Reaching a generic mission marker is not equivalent to standing on a
// tile from which the stock Interact_PlantBomb action has a target.
static function bool ShouldSeekMonumentPlantAnchor(bool bSabotageCC,
    int KnownEnemyCount, bool bImmediateThreats, bool bBleeding,
    bool bOwnPlantAbility)
{
    return bSabotageCC && KnownEnemyCount == 0 && !bImmediateThreats
        && !bBleeding && bOwnPlantAbility;
}

// The source bonus in APX_CombatPlanner only affects an ALREADY legal
// attack; the post-PlantBomb movement goal must also recognize an active
// death-removable mind-control source. Never use the Priest archetype or
// historical success alone as proof of an active link.
static function bool ShouldPreferVerifiedSweepControlSource(bool bNativeSweep,
    int ReleasedAllies, float HealthFraction)
{
    return bNativeSweep && ReleasedAllies > 0 && HealthFraction >= 0.40;
}

// Combat position utility considers all current enemies. A verified control
// source therefore needs its own bounded preference, not just a different
// ClosestTile seed. Do not reward progress on the last AP or increased risk;
// native move/path, support and tactical opportunity checks still apply.
static function float SweepControlSourceProgressBonus(bool bVerifiedSourceGoal,
    float CurrentDistance, float CandidateDistance, int StandardAP,
    float CurrentRisk, float CandidateRisk)
{
    if (!bVerifiedSourceGoal || StandardAP < 2)
        return 0.0;
    if (CurrentDistance < 0.0 || CandidateDistance < 0.0)
        return 0.0;
    if (CurrentRisk < 0.0 || CandidateRisk < 0.0 || CandidateRisk > CurrentRisk)
        return 0.0;
    return FMin(12.0, FMax(0.0, CurrentDistance - CandidateDistance) * 2.0);
}

/** Select the existing mission goal; GoalSource describes the winning branch only. */
static function bool FindGoal(XComGameState_Unit UnitState, out MissionGoal Goal,
    out array<StateObjectReference> VisibleEnemies,
    optional int BerserkerFocusTargetID, optional bool bBerserkerFocusGoal,
    optional int RangedFocusTargetID, optional bool bRangedFocusGoal,
    optional out string GoalSource)
{
    local XComGameState_InteractiveObject ObjectState;
    local XComGameState_Unit OtherUnit;
    local XComGameState_EvacZone EvacZone;
    local XComGameState_BattleData BattleData;
    local StateObjectReference EnemyRef;
    local array<StateObjectReference> ImmediateEnemies;
    local MissionGoal EmptyGoal;
    local TTile SabotageGoalTile;
    local string SabotageGoalSource;
    local int PlantObjectivePhase, MonumentNativeGoalStatus, SabotageNativeGoalStatus;
    local int SweepScanIndex, ReleasedAllies, LinkedEnemies, BestSourceID;
    local float HealthFraction, CandidatePriority, BestSourcePriority;
    local TTile BestSourceTile;
    local bool bCompletedStrategyObjective, bBerserkerSweep, bSkipUnverifiedPlantMarker;

    Goal = EmptyGoal;
    GoalSource = "none";

    GetVisibleThreats(UnitState, VisibleEnemies);
    GetImmediateThreats(UnitState, ImmediateEnemies);
    Goal.bImmediateThreats = ImmediateEnemies.Length > 0;
    EvacZone = class'XComGameState_EvacZone'.static.GetEvacZone(eTeam_XCom);
    if (EvacZone != none && ShouldEvacuate(UnitState))
    {
        GoalSource = "evac";
        Goal.Tile = EvacZone.CenterLocation;
        Goal.bFound = true;
        return true;
    }

    // A planted bomb is the win condition, not the number of enemies
    // confronted. This is deliberately scoped to the Blood Killer-style
    // BerserkerMP challenge, keeping all other mission policies unchanged.
    BattleData = XComGameState_BattleData(`XCOMHISTORY.GetSingleGameStateObjectForClass(
        class'XComGameState_BattleData', true));
    if (BattleData != none)
    {
        PlantObjectivePhase = class'APX_PlantInteractionKnowledge'.static.NativePlantObjectivePhase(BattleData);
        // Only the exact native PlantBomb completion establishes Sweep. An
        // empty/missing definition, used object or proximity is not completion.
        bCompletedStrategyObjective = PlantObjectivePhase == 1;
        bBerserkerSweep = default.PrioritizeBerserkerSabotage
            && UnitState.GetMyTemplateName() == 'BerserkerMP'
            && BattleData.MapData.ActiveMission.sType == "SabotageTransmitter"
            && bCompletedStrategyObjective;

        // When a LIVE, native-visible controller is currently holding one
        // of our formerly XCOM-owned units, prioritize reaching the controller
        // during Sweep rather than marching toward a generic distant contact.
        // This reuses the exact source-effect and original-owner evidence
        // already needed by ScoreAttack; no Priest template inference, enemy
        // AP, cooldown or hidden AI intent is consulted. The normal move path,
        // AP, support, exposure and hazard gates remain authoritative.
        HealthFraction = UnitState.GetCurrentStat(eStat_HP)
            / FMax(1.0, UnitState.GetMaxStat(eStat_HP));
        if (bBerserkerSweep && HealthFraction >= 0.40
            && !HasBleedingSquadmate(UnitState))
        {
            BestSourcePriority = -100000.0;
            for (SweepScanIndex = 0;
                 SweepScanIndex < Min(24, VisibleEnemies.Length); ++SweepScanIndex)
            {
                OtherUnit = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(
                    VisibleEnemies[SweepScanIndex].ObjectID));
                if (OtherUnit == none || !OtherUnit.IsAlive()
                    || OtherUnit.IsIncapacitated() || OtherUnit.bRemovedFromPlay
                    || OtherUnit.GetMyTemplate() == none
                    || OtherUnit.GetMyTemplate().bIsCosmetic
                    || !UnitState.IsEnemyUnit(OtherUnit)
                    || class'APX_CombatPlanner'.static.IsReclaimableControlledSquadmate(
                        UnitState, OtherUnit))
                    continue;
                ReleasedAllies = 0;
                LinkedEnemies = 0;
                class'APX_CombatPlanner'.static.GetKnownSourceBenefits(
                    UnitState, OtherUnit, ReleasedAllies, LinkedEnemies);
                if (!ShouldPreferVerifiedSweepControlSource(bBerserkerSweep,
                    ReleasedAllies, HealthFraction))
                    continue;
                CandidatePriority = 95.0 + float(Min(3, ReleasedAllies)) * 12.0
                    - TileDistance(UnitState.TileLocation, OtherUnit.TileLocation) * 0.5;
                if (CandidatePriority <= BestSourcePriority)
                    continue;
                BestSourcePriority = CandidatePriority;
                BestSourceTile = OtherUnit.TileLocation;
                BestSourceID = OtherUnit.ObjectID;
            }
            if (BestSourceID > 0)
            {
                GoalSource = "sweep_control_source";
                Goal.Tile = BestSourceTile;
                Goal.Value = BestSourcePriority;
                Goal.bFound = true;
                Goal.bCombat = true;
                Goal.bSweepControlSourceGoal = true;
                `log("Berserker sweep control source|unit=" $ UnitState.ObjectID
                    $ "|source=" $ BestSourceID $ "|priority=" $ BestSourcePriority
                    $ "|target_x=" $ BestSourceTile.X
                    $ "|target_y=" $ BestSourceTile.Y
                    $ "|target_z=" $ BestSourceTile.Z, true, 'AutoplayXCom2');
                return true;
            }
        }

        // One verified member of one retained AIGroup is the squad's shared
        // destination during the short opening or mandatory post-X4 sweep.
        // Do not grant native attacks/LOS to a contact known only by full intel.
        // Once the real timer becomes urgent the existing X4 route wins.
        if ((bBerserkerSweep || bBerserkerFocusGoal)
            && UnitState.GetMyTemplateName() == 'BerserkerMP'
            && BattleData.MapData.ActiveMission.sType == "SabotageTransmitter"
            && BerserkerFocusTargetID > 0)
        {
            OtherUnit = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(
                BerserkerFocusTargetID));
            if (OtherUnit != none && OtherUnit.IsAlive()
                && !OtherUnit.IsIncapacitated() && !OtherUnit.bRemovedFromPlay
                && UnitState.IsEnemyUnit(OtherUnit)
                && VisibleEnemies.Find('ObjectID', BerserkerFocusTargetID) != INDEX_NONE
                && !class'APX_CombatPlanner'.static.IsReclaimableControlledSquadmate(
                    UnitState, OtherUnit))
            {
                GoalSource = "berserker_focus";
                Goal.Tile = OtherUnit.TileLocation;
                Goal.Value = 70.0;
                Goal.bFound = true;
                Goal.bCombat = true;
                return true;
            }
        }
        if (ShouldPrioritizeBerserkerSabotage(default.PrioritizeBerserkerSabotage,
            UnitState.GetMyTemplateName() == 'BerserkerMP',
            BattleData.MapData.ActiveMission.sType == "SabotageTransmitter",
            bCompletedStrategyObjective)
            && FindBerserkerSabotageGoal(UnitState, BattleData,
                SabotageGoalTile, SabotageGoalSource, SabotageNativeGoalStatus))
        {
            // A successful movement goal need not be a verified native X4 anchor.
            GoalSource = "x4_map_marker_unverified";
            if (SabotageNativeGoalStatus > 0)
                GoalSource = "native_objective";
            Goal.Tile = SabotageGoalTile;
            Goal.Value = 115.0;
            Goal.bFound = true;
            Goal.bCombat = false;
            Goal.bBerserkerSabotageGoal = true;
            Goal.BerserkerSabotageGoalSource = SabotageGoalSource;
            return true;
        }
        if (SabotageGoalSource == "plant_interaction_already_used")
            bSkipUnverifiedPlantMarker = true;
    }

    // SabotageCC/Gatecrasher's stock X4 interaction anchor may be above
    // the generic ObjectiveLocation marker. Once the map is cleared,
    // follow the same bounded native actor/socket discovery used by
    // Berserker sabotage, rather than stopping <=3 tiles from a marker
    // with AA_NoTargets. This changes a MOVE goal only: actual planting
    // still requires stock AA_Success and the owned native ability.
    if (BattleData != none
        && BattleData.MapData.ActiveMission.sType == "SabotageCC"
        && ShouldSeekMonumentPlantAnchor(true, VisibleEnemies.Length,
            Goal.bImmediateThreats, HasBleedingSquadmate(UnitState),
            UnitState.FindAbility('Interact_PlantBomb').ObjectID > 0))
    {
        MonumentNativeGoalStatus = class'APX_PlantInteractionKnowledge'.static.FindInteractionGoal(
            UnitState, SabotageGoalTile, SabotageGoalSource);
        if (MonumentNativeGoalStatus > 0)
        {
            GoalSource = "native_objective";
            Goal.Tile = SabotageGoalTile;
            Goal.Value = 115.0;
            Goal.bFound = true;
            Goal.bCombat = false;
            `log("Native monument plant approach|unit=" $ UnitState.ObjectID
                $ "|goal_x=" $ SabotageGoalTile.X $ "|goal_y=" $ SabotageGoalTile.Y
                $ "|goal_z=" $ SabotageGoalTile.Z $ "|source=" $ SabotageGoalSource,
                true, 'AutoplayXCom2');
            return true;
        }
    }

    // For already revealed ranged squads, choose a single CURRENTLY
    // player-visible enemy from the retained AIGroup. This is active contact
    // coordination, not a pursuit order for a distant undiscovered pod.
    // Rescue, evacuation, active deadlines and the Blood Killer X4 override.
    if (bRangedFocusGoal && RangedFocusTargetID > 0
        && Goal.bImmediateThreats && !UnitState.IsConcealed()
        && !UnitState.IsMeleeOnly()
        && UnitState.GetMyTemplateName() != 'BerserkerMP'
        && !HasBleedingSquadmate(UnitState)
        && !HasActiveMissionDeadline())
    {
        OtherUnit = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(
            RangedFocusTargetID));
        if (OtherUnit != none && OtherUnit.IsAlive() && !OtherUnit.IsIncapacitated()
            && !OtherUnit.bRemovedFromPlay && UnitState.IsEnemyUnit(OtherUnit)
            && VisibleEnemies.Find('ObjectID', RangedFocusTargetID) != INDEX_NONE
            && !class'APX_CombatPlanner'.static.IsReclaimableControlledSquadmate(
                UnitState, OtherUnit))
        {
            GoalSource = "revealed_focus";
            Goal.Tile = OtherUnit.TileLocation;
            Goal.Value = 45.0;
            Goal.bFound = true;
            Goal.bCombat = true;
            Goal.bRangedFocusGoal = true;
            return true;
        }
    }

    // A squadmate's actual contact can still threaten this soldier. Distant
    // full-intel positions do not activate this combat-priority shortcut.
    // Evacuation above remains an explicit exception.
    foreach ImmediateEnemies(EnemyRef)
    {
        OtherUnit = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(EnemyRef.ObjectID));
        if (class'APX_CombatPlanner'.static.IsReclaimableControlledSquadmate(UnitState, OtherUnit))
            continue;
        ConsiderGoal(UnitState, OtherUnit.TileLocation, 40, true, Goal);
    }
    if (Goal.bFound)
    {
        GoalSource = "immediate_enemy";
        return true;
    }

    // PlantBomb is complete: use the existing known-enemy pursuit for Sweep,
    // rather than returning to unrelated glints or the old objective marker.
    if (bBerserkerSweep)
    {
        foreach VisibleEnemies(EnemyRef)
        {
            OtherUnit = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(EnemyRef.ObjectID));
            if (class'APX_CombatPlanner'.static.IsReclaimableControlledSquadmate(UnitState, OtherUnit))
                continue;
            ConsiderGoal(UnitState, OtherUnit.TileLocation, 40, true, Goal);
        }
        if (Goal.bFound)
            GoalSource = "known_enemy_sweep";
        return Goal.bFound;
    }

    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_InteractiveObject', ObjectState)
    {
        if (!bSkipUnverifiedPlantMarker
            && IsUnfinishedObject(ObjectState) && ObjectState.GetRequiresObjectiveGlint())
            ConsiderGoal(UnitState, ObjectState.TileLocation, 100, false,
                Goal);
    }

    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', OtherUnit)
    {
        if (OtherUnit.ObjectID == UnitState.ObjectID || OtherUnit.bRemovedFromPlay
            || OtherUnit.IsUnitAffectedByEffectName(class'X2AbilityTemplateManager'.default.BeingCarriedEffectName))
            continue;
        // ObjectiveInfo also marks combat objectives. Do not rush into melee
        // range of a hostile boss as though it were a civilian to rescue.
        if (HasObjectiveInfo(OtherUnit) && !OtherUnit.IsPlayerControlled()
            && (!UnitState.IsEnemyUnit(OtherUnit)
                || OtherUnit.GetMyTemplateName() == 'HostileVIPCivilian')
            && class'X2TacticalVisibilityHelpers'.static.IsUnitVisibleToLocalPlayer(OtherUnit.ObjectID, -1))
            ConsiderGoal(UnitState, OtherUnit.TileLocation, 95, false,
                Goal);
        else if (OtherUnit.IsAlive() && OtherUnit.GetTeam() == eTeam_Neutral
            && OtherUnit.RescueRingRadius > 0
            && class'X2TacticalVisibilityHelpers'.static.IsUnitVisibleToLocalPlayer(OtherUnit.ObjectID, -1))
            ConsiderGoal(UnitState, OtherUnit.TileLocation, 80, false,
                Goal);
    }

    if (Goal.bFound)
        GoalSource = "mission_object";
    if (!Goal.bFound && !bSkipUnverifiedPlantMarker)
    {
        BattleData = XComGameState_BattleData(`XCOMHISTORY.GetSingleGameStateObjectForClass(class'XComGameState_BattleData', true));
        if (BattleData != none && VSizeSq(BattleData.MapData.ObjectiveLocation) > 1)
        {
            Goal.Tile = `XWORLD.GetTileCoordinatesFromPosition(BattleData.MapData.ObjectiveLocation);
            Goal.bCombat = false;
            Goal.bFound = TileDistance(UnitState.TileLocation, Goal.Tile) > 3;
            if (Goal.bFound)
                GoalSource = "map_objective";
        }
    }
    // Full knowledge supplies a pursuit fallback, not a universal override of
    // timed objectives, VIPs, evacuation or the mission's own destination.
    if (ShouldPursueKnownEnemies(class'APX_FullIntel'.default.EnableFullIntel,
        Goal.bFound, VisibleEnemies.Length))
    {
        foreach VisibleEnemies(EnemyRef)
        {
            OtherUnit = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(EnemyRef.ObjectID));
            if (class'APX_CombatPlanner'.static.IsReclaimableControlledSquadmate(UnitState, OtherUnit))
                continue;
            ConsiderGoal(UnitState, OtherUnit.TileLocation, 40, true, Goal);
        }
        if (Goal.bFound)
            GoalSource = "known_enemy_pursuit";
    }
    return Goal.bFound;
}

// Retain the historical API name for risk consumers. In full-intel mode this
// list includes distant known enemies; policy gates use GetImmediateThreats.
static function GetVisibleThreats(XComGameState_Unit UnitState,
    out array<StateObjectReference> VisibleEnemies)
{
    class'APX_FullIntel'.static.GetKnownEnemies(UnitState, VisibleEnemies);
    FilterLiveThreats(UnitState, VisibleEnemies);
}

// Policy gates use actual squad-visible threats. A unit known elsewhere on the
// map must not universally suppress objective travel or safe loot approaches.
static function GetImmediateThreats(XComGameState_Unit UnitState,
    out array<StateObjectReference> VisibleEnemies)
{
    VisibleEnemies.Length = 0;
    if (UnitState == none || `XCOMHISTORY == none)
        return;
    class'X2TacticalVisibilityHelpers'.static.GetAllVisibleEnemiesForPlayer(
        UnitState.ControllingPlayer.ObjectID, VisibleEnemies);
    FilterLiveThreats(UnitState, VisibleEnemies);
}

static function FilterLiveThreats(XComGameState_Unit UnitState,
    out array<StateObjectReference> VisibleEnemies)
{
    local int Index;
    local XComGameState_Unit Enemy;

    for (Index = VisibleEnemies.Length - 1; Index >= 0; --Index)
    {
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(VisibleEnemies[Index].ObjectID));
        if (Enemy == none || !Enemy.IsAlive() || Enemy.IsIncapacitated()
            || Enemy.bRemovedFromPlay || Enemy.IsCivilian()
            || Enemy.GetMyTemplate() == none || Enemy.GetMyTemplate().bIsCosmetic
            || !UnitState.IsEnemyUnit(Enemy)
            || Enemy.GetMyTemplateName() == 'HostileVIPCivilian')
            VisibleEnemies.Remove(Index, 1);
    }
}

static function bool HasCombatThreats(XComGameState_Unit UnitState)
{
    local array<StateObjectReference> VisibleEnemies;
    GetImmediateThreats(UnitState, VisibleEnemies);
    return VisibleEnemies.Length > 0;
}

// Directional cover and tile LOS estimate exposure, not next-turn hit chance.
// Enemy movement and ability conditions can still change the eventual shot.
static function float DirectionalRisk(int CoverLevel, float Distance,
    bool bCanTakeCover, bool bMeleeOnly)
{
    local float Risk;

    if (bMeleeOnly)
        return FMax(0.0, 12.0 - Distance) * 4.0;
    Risk = 30.0;
    if (!bCanTakeCover)
        Risk = 12.0;
    if (bCanTakeCover && CoverLevel == 2)
        Risk = 3.0;
    if (bCanTakeCover && CoverLevel == 1)
        Risk = 10.0;
    return Risk * FClamp(18.0 / FMax(1.0, Distance), 0.2, 1.0) + FMax(0.0, 4.0 - Distance) * 5.0;
}

static function float CombinedExposure(float SumRisk, float WorstRisk, float HealthFraction)
{
    // One open flank cannot be cancelled out by several full-cover directions.
    return (SumRisk * 0.65 + WorstRisk * 0.75) * (1.0 + (1.0 - FClamp(HealthFraction, 0.0, 1.0)) * 0.6);
}

static function float KnownThreatRisk(float Risk, bool bClearLOS, bool bMeleeOnly)
{
    // An enemy behind a solid obstruction is a possible next-turn threat, not
    // an immediate uncovered shot. Melee danger still depends on proximity.
    if (!bClearLOS && !bMeleeOnly)
        return Risk * 0.35;
    return Risk;
}

static function int MeleeMovementActions(int StandardActions, int AttackCost,
    int MovementRangeAdjustment, bool bMovingAttack)
{
    if (bMovingAttack)
        return Max(0, StandardActions - Max(0, MovementRangeAdjustment));
    return Max(0, StandardActions - Max(0, AttackCost));
}

static function float MeleeReachFromBudget(float MoveTilesPerAction,
    int MoveActions, float AttackRangeTiles)
{
    return FMax(0.0, MoveTilesPerAction) * float(Max(0, MoveActions))
        + FMax(0.0, AttackRangeTiles);
}

/** Estimate next-turn reach in tiles from a fresh ordinary turn budget.
 * Optional outputs describe the same longest-reaching action. Discard them
 * on a negative result. No current enemy action points are consulted.
 */
static function float GetMeleeThreatReach(XComGameState_Unit Enemy,
    optional out XComGameState_Ability ReachAbility, optional out float StrikeTiles,
    optional out int MoveBudgetAP)
{
    local StateObjectReference AbilityRef;
    local XComGameState_Ability Ability;
    local X2AbilityTemplate Template;
    local X2AbilityCost Cost;
    local X2AbilityCost_ActionPoints APCost;
    local X2AbilityTarget_MovingMelee MovingTarget;
    local X2AbilityTarget_Single SingleTarget;
    local X2AbilityMultiTarget_Cone Cone;
    local XComGameState_Item SourceWeapon;
    local int StandardActions, AttackCost, MoveActions;
    local float MoveTilesPerAction, AttackRangeTiles, BestReach, Reach;
    local bool bHasAPCost;

    ReachAbility = none;
    StrikeTiles = 0.0;
    MoveBudgetAP = 0;
    if (Enemy == none || !Enemy.IsMeleeOnly() || Enemy.Abilities.Length > 64)
        return -1.0;
    StandardActions = class'X2CharacterTemplateManager'.default.StandardActionsPerTurn;
    if (StandardActions <= 0)
        return -1.0;
    MoveTilesPerAction = FMax(0.0, Enemy.GetCurrentStat(eStat_Mobility))
        * class'XComWorldData'.const.WORLD_METERS_TO_UNITS_MULTIPLIER
        / class'XComWorldData'.const.WORLD_StepSize;
    BestReach = -1.0;
    foreach Enemy.Abilities(AbilityRef)
    {
        Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(AbilityRef.ObjectID));
        if (Ability == none || Ability.bRemoved || Ability.OwnerStateObject.ObjectID != Enemy.ObjectID)
            continue;
        Template = Ability.GetMyTemplate();
        if (Template == none || Template.Hostility != eHostility_Offensive
            || Template.AbilityToHitCalc == none
            || !Template.AbilityToHitCalc.IsA('X2AbilityToHitCalc_StandardMelee'))
            continue;
        AttackCost = 0;
        bHasAPCost = false;
        foreach Template.AbilityCosts(Cost)
        {
            APCost = X2AbilityCost_ActionPoints(Cost);
            if (APCost == none)
                continue;
            // Even a bFreeCost ability can require AP to pass CanAfford.
            if (APCost.AllowedTypes.Find(class'X2CharacterTemplateManager'.default.StandardActionPoint) == INDEX_NONE)
                return -1.0;
            if (APCost.bAddWeaponTypicalCost)
            {
                SourceWeapon = Ability.GetSourceWeapon();
                if (SourceWeapon == none || X2WeaponTemplate(SourceWeapon.GetMyTemplate()) == none)
                    return -1.0;
            }
            bHasAPCost = true;
            AttackCost += APCost.GetPointCost(Ability, Enemy);
        }
        if (!bHasAPCost || AttackCost < 0 || AttackCost > StandardActions)
            return -1.0;
        MovingTarget = X2AbilityTarget_MovingMelee(Template.AbilityTargetStyle);
        Cone = X2AbilityMultiTarget_Cone(Template.AbilityMultiTargetStyle);
        if (MovingTarget != none && Template.AbilityMultiTargetStyle == none)
        {
            if (MovingTarget.MovementRangeAdjustment < 0)
                return -1.0;
            MoveActions = MeleeMovementActions(StandardActions, AttackCost,
                MovingTarget.MovementRangeAdjustment, true);
            AttackRangeTiles = class'XComWorldData'.const.WORLD_Melee_Range_Meters
                * class'XComWorldData'.const.WORLD_METERS_TO_UNITS_MULTIPLIER
                / class'XComWorldData'.const.WORLD_StepSize;
        }
        else if (Template.AbilityTargetStyle != none
            && Template.AbilityTargetStyle.Class == class'X2AbilityTarget_Single'
            && Template.AbilityMultiTargetStyle == none)
        {
            SingleTarget = X2AbilityTarget_Single(Template.AbilityTargetStyle);
            if (!SingleTarget.OnlyIncludeTargetsInsideWeaponRange)
                return -1.0;
            // Stock StandardMelee (including psi zombies) uses this stationary
            // style. The native getter resolves weapon range into world units;
            // iRange is not necessarily zero and must not be guessed in tiles.
            AttackRangeTiles = SingleTarget.GetHitRange(Ability) / class'XComWorldData'.const.WORLD_StepSize;
            if (AttackRangeTiles <= 0.0)
                return -1.0;
            MoveActions = MeleeMovementActions(StandardActions, AttackCost, 0, false);
        }
        else if (X2AbilityTarget_Cursor(Template.AbilityTargetStyle) != none && Cone != none)
        {
            // Cone.GetHitRange explicitly returns world units, including its
            // configured geometry. Cursor.GetCursorRangeMeters has a separate
            // contract and must not be interpreted as a tile distance here.
            AttackRangeTiles = Cone.GetHitRange(Ability) / class'XComWorldData'.const.WORLD_StepSize;
            if (AttackRangeTiles <= 0.0)
                return -1.0;
            MoveActions = MeleeMovementActions(StandardActions, AttackCost, 0, false);
        }
        else
            return -1.0;
        Reach = MeleeReachFromBudget(MoveTilesPerAction, MoveActions, AttackRangeTiles);
        if (Reach > BestReach)
        {
            BestReach = Reach;
            ReachAbility = Ability;
            StrikeTiles = AttackRangeTiles;
            MoveBudgetAP = MoveActions;
            // Even a free independent follow-up needs a live turn after moving.
            if (MovingTarget == none)
                MoveBudgetAP = Min(MoveActions, StandardActions - 1);
        }
    }
    return BestReach;
}

// A caller-owned snapshot aligned with its unchanged visible-contact list.
// Build once per movement search; neither enemy templates nor class defaults
// are cached across decisions or mutated by this optimization.
static function GetMeleeThreatReaches(XComGameState_Unit UnitState,
    const out array<StateObjectReference> VisibleEnemies, out array<float> Reaches)
{
    local XComGameState_Unit Enemy;
    local int Index;

    Reaches.Length = VisibleEnemies.Length;
    for (Index = 0; Index < VisibleEnemies.Length; ++Index)
    {
        Reaches[Index] = -1.0;
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(VisibleEnemies[Index].ObjectID));
        if (UnitState != none && Enemy != none && Enemy.IsAlive()
            && !Enemy.IsIncapacitated() && !Enemy.bRemovedFromPlay
            && UnitState.IsEnemyUnit(Enemy) && Enemy.IsMeleeOnly())
            Reaches[Index] = GetMeleeThreatReach(Enemy);
    }
}

static function float MeleeReachRisk(float Distance, float Reach)
{
    local float LegacyRisk;

    LegacyRisk = DirectionalRisk(0, Distance, false, true);
    if (Reach >= 0.0 && Distance <= Reach)
        return FMax(30.0, LegacyRisk);
    // Preserve residual legacy risk outside the recognized envelope. Crossing
    // its edge is not a guarantee of safety against all paths or abilities.
    return LegacyRisk;
}

// Caller-owned weights share the same visible-contact order as reach values.
// Snapshot once per search so weapon metadata is not re-read for every tile.
static function GetThreatWeights(XComGameState_Unit UnitState,
    const out array<StateObjectReference> VisibleEnemies, out array<float> Weights)
{
    local XComGameState_Unit Enemy;
    local int Index;

    Weights.Length = VisibleEnemies.Length;
    for (Index = 0; Index < VisibleEnemies.Length; ++Index)
    {
        Weights[Index] = 1.0;
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(VisibleEnemies[Index].ObjectID));
        if (Enemy != none && Enemy.IsAlive() && !Enemy.bRemovedFromPlay
            && UnitState != none && UnitState.IsEnemyUnit(Enemy))
            // At most once per visible contact per movement search:
            // the public installed ability templates reveal potential AoE,
            // control and support. Never read enemy cooldown, AP or intent.
            Weights[Index] = class'APX_EnemyKnowledge'.static.TargetThreat(Enemy)
                + class'APX_EnemyKnowledge'.static.SoloPressure(UnitState, Enemy);
    }
}

// Shared per-contact estimate for movement, defensive actions and diagnostics.
// Callers must first restrict Enemy to their player-visible hostile contacts.
static function float ThreatRiskAtTile(XComGameState_Unit UnitState,
    XComGameState_Unit Enemy, TTile Tile, optional float KnownMeleeReach=-2.0,
    optional float KnownThreatWeight=-1.0)
{
    local vector TargetLocation, EnemyLocation;
    local float Angle, Risk, MeleeReach, Weight, TargetWeight;
    local ECoverType Cover;
    local int CoverLevel;
    local GameRulesCache_VisibilityInfo Visibility;
    local TTile EnemyTile;
    local bool bClearLOS;

    if (UnitState == none || Enemy == none || !Enemy.IsAlive()
        || Enemy.IsIncapacitated() || Enemy.bRemovedFromPlay || !UnitState.IsEnemyUnit(Enemy))
        return 0.0;
    TargetWeight = class'APX_EnemyKnowledge'.static.TargetStatusWeight(UnitState);
    Weight = KnownThreatWeight;
    if (Weight < 0.0)
        Weight = class'APX_EnemyKnowledge'.static.ThreatWeight(Enemy);
    if (Enemy.IsMeleeOnly())
    {
        MeleeReach = KnownMeleeReach;
        if (MeleeReach == -2.0)
            MeleeReach = GetMeleeThreatReach(Enemy);
        // Legacy melee also ignores cover and LOS. A recognized -1 fallback
        // need not repeat the template scan or those unrelated native queries.
        return MeleeReachRisk(TileDistance(Tile, Enemy.TileLocation), MeleeReach) * Weight * TargetWeight;
    }
    TargetLocation = `XWORLD.GetPositionFromTileCoordinates(Tile);
    EnemyLocation = `XWORLD.GetPositionFromTileCoordinates(Enemy.TileLocation);
    Cover = `XWORLD.GetCoverTypeForTarget(EnemyLocation, TargetLocation, Angle);
    CoverLevel = 0;
    if (Cover == CT_Standing)
        CoverLevel = 2;
    else if (Cover == CT_MidLevel)
        CoverLevel = 1;
    Risk = DirectionalRisk(CoverLevel, TileDistance(Tile, Enemy.TileLocation),
        UnitState.GetMyTemplate().bCanTakeCover, Enemy.IsMeleeOnly());
    EnemyTile = Enemy.TileLocation;
    bClearLOS = `XWORLD.CanSeeTileToTile(EnemyTile, Tile, Visibility);
    return KnownThreatRisk(Risk, bClearLOS, Enemy.IsMeleeOnly()) * Weight * TargetWeight;
}

static function float ExposureRisk(XComGameState_Unit UnitState, TTile Tile,
    array<StateObjectReference> VisibleEnemies,
    optional const out array<float> MeleeThreatReaches,
    optional const out array<float> ThreatWeights)
{
    local XComGameState_Unit Enemy;
    local float Risk, SumRisk, WorstRisk, KnownMeleeReach, KnownWeight;
    local int Index;

    for (Index = 0; Index < VisibleEnemies.Length; ++Index)
    {
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(VisibleEnemies[Index].ObjectID));
        KnownMeleeReach = -2.0;
        if (MeleeThreatReaches.Length == VisibleEnemies.Length)
            KnownMeleeReach = MeleeThreatReaches[Index];
        KnownWeight = -1.0;
        if (ThreatWeights.Length == VisibleEnemies.Length)
            KnownWeight = ThreatWeights[Index];
        Risk = ThreatRiskAtTile(UnitState, Enemy, Tile, KnownMeleeReach, KnownWeight);
        SumRisk += Risk;
        WorstRisk = FMax(WorstRisk, Risk);
    }
    return CombinedExposure(SumRisk, WorstRisk, UnitState.GetCurrentStat(eStat_HP)
        / FMax(1.0, UnitState.GetMaxStat(eStat_HP)));
}

static function bool AreaRiskPointInside(float DX, float DY, float DZ,
    float RadiusTiles)
{
    return RadiusTiles > 0.0
        && DX * DX + DY * DY + DZ * DZ <= RadiusTiles * RadiusTiles;
}

static function float ScoreSharedAreaTargets(int TargetCount, float Weight)
{
    local int ExtraTargets;

    if (TargetCount < 2 || Weight <= 0.0)
        return 0.0;
    ExtraTargets = Min(4, TargetCount - 1);
    return FMin(48.0, Weight * float(ExtraTargets * (ExtraTargets + 1)) * 0.5);
}

static function vector AreaRiskLocation(TTile Tile)
{
    local vector Position;

    Position.X = Tile.X;
    Position.Y = Tile.Y;
    Position.Z = Tile.Z * 0.5; // Same vertical estimate as TileDistance.
    return Position;
}

// Only shared areas containing the moving unit contribute to its position.
// A distant stationary cluster must not penalize every unrelated move.
static function int CountSharedAreaTargets(vector Candidate, vector Center,
    const out array<vector> Positions, float RadiusTiles)
{
    local vector Delta, Position;
    local int Count;

    Delta = Candidate - Center;
    if (!AreaRiskPointInside(Delta.X, Delta.Y, Delta.Z, RadiusTiles))
        return 0;
    foreach Positions(Position)
    {
        Delta = Position - Center;
        if (AreaRiskPointInside(Delta.X, Delta.Y, Delta.Z, RadiusTiles))
            ++Count;
    }
    return Count;
}

// Bounded geometry only: no ability activation, hidden enemy intent or native
// previews. Midpoints catch blasts aimed between units; centroids catch compact
// triangles. This samples possible areas rather than proving native hit lists.
static function int WorstSharedAreaTargets(TTile Tile,
    const out array<TTile> FriendlyTiles, float RadiusTiles)
{
    local array<vector> Positions;
    local vector Candidate, Position, Delta, Center;
    local TTile FriendlyTile;
    local int Index, OtherIndex, Worst;

    if (RadiusTiles <= 0.0 || FriendlyTiles.Length == 0)
        return 1;
    Candidate = AreaRiskLocation(Tile);
    Positions.AddItem(Candidate);
    foreach FriendlyTiles(FriendlyTile)
    {
        Position = AreaRiskLocation(FriendlyTile);
        Delta = Position - Candidate;
        // Beyond the diameter a friend cannot share this estimated area.
        if (!AreaRiskPointInside(Delta.X, Delta.Y, Delta.Z, RadiusTiles * 2.0))
            continue;
        Positions.AddItem(Position);
        if (Positions.Length >= 13) // Candidate plus at most 12 nearby friends.
            break;
    }
    Worst = CountSharedAreaTargets(Candidate, Candidate, Positions, RadiusTiles);
    for (Index = 1; Index < Positions.Length; ++Index)
    {
        Worst = Max(Worst, CountSharedAreaTargets(Candidate, Positions[Index],
            Positions, RadiusTiles));
        Center = (Candidate + Positions[Index]) * 0.5;
        Worst = Max(Worst, CountSharedAreaTargets(Candidate, Center,
            Positions, RadiusTiles));
        for (OtherIndex = Index + 1; OtherIndex < Positions.Length; ++OtherIndex)
        {
            Center = (Positions[Index] + Positions[OtherIndex]) * 0.5;
            Worst = Max(Worst, CountSharedAreaTargets(Candidate, Center,
                Positions, RadiusTiles));
            Center = (Candidate + Positions[Index] + Positions[OtherIndex]) / 3.0;
            Worst = Max(Worst, CountSharedAreaTargets(Candidate, Center,
                Positions, RadiusTiles));
        }
    }
    return Worst;
}

// Soft support and blast-spacing preferences, not tile reservations. The
// controller submits one action and recomputes from the resulting live state.
static function float SquadPositionScore(XComGameState_Unit UnitState, TTile Tile)
{
    local XComGameState_Unit Friend;
    local array<TTile> AreaFriends;
    local float Distance, NearestDistance, Result;
    local bool bHasSupport;

    NearestDistance = 100000.0;
    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Friend)
    {
        if (Friend.ObjectID == UnitState.ObjectID || !Friend.IsAlive()
            || Friend.bRemovedFromPlay || Friend.IsCivilian()
            || Friend.GetMyTemplate().bIsCosmetic
            || Friend.GetAssociatedPlayerID() != UnitState.GetAssociatedPlayerID()
            || !UnitState.IsFriendlyUnit(Friend))
            continue;
        Distance = TileDistance(Tile, Friend.TileLocation);
        // Living downed soldiers remain potential blast victims, but cannot
        // anchor the support envelope or provide combat cohesion.
        if (default.SquadAreaRiskWeight > 0.0 && default.SquadAreaRiskRadiusTiles > 0.0
            && Distance <= default.SquadAreaRiskRadiusTiles * 2.0
            && AreaFriends.Length < 12)
            AreaFriends.AddItem(Friend.TileLocation);
        if (Friend.IsIncapacitated())
            continue;
        NearestDistance = FMin(NearestDistance, Distance);
        Result -= FMax(0.0, default.SquadSeparationTiles - Distance) * 5.0;
        bHasSupport = true;
    }
    if (bHasSupport)
        Result -= FMin(30.0, FMax(0.0, NearestDistance - default.SquadSupportDistance) * 4.0);
    if (default.SquadAreaRiskWeight > 0.0)
        Result -= ScoreSharedAreaTargets(WorstSharedAreaTargets(Tile, AreaFriends,
            default.SquadAreaRiskRadiusTiles), default.SquadAreaRiskWeight);
    return Result;
}

// A soldier with spent AP still anchors the formation. Use only known friendly
// positions; no hidden enemy state participates in this support envelope.
static function float NearestSupportDistance(XComGameState_Unit UnitState, TTile Tile)
{
    local XComGameState_Unit Friendly;
    local float Distance, Nearest;
    local bool bFound;

    Nearest = 1000000.0;
    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Friendly)
    {
        if (Friendly.ObjectID == UnitState.ObjectID || !Friendly.IsAlive()
            || Friendly.IsIncapacitated() || Friendly.bRemovedFromPlay
            || Friendly.GetAssociatedPlayerID() != UnitState.GetAssociatedPlayerID()
            || Friendly.GetTeam() != eTeam_XCom || Friendly.IsCivilian()
            || Friendly.GetMyTemplate().bIsCosmetic)
            continue;
        Distance = TileDistance(Tile, Friendly.TileLocation);
        Nearest = FMin(Nearest, Distance);
        bFound = true;
    }
    // A lone survivor must remain able to advance.
    return bFound ? Nearest : 0.0;
}

/** Penalize newly created isolation near a surviving melee attacker.
 * A lone soldier, a regrouping move or a nearby supporter costs nothing.
 */
static function float LandingSupportCost(XComGameState_Unit Soldier, TTile Tile)
{
    local float After, Before;

    After = NearestSupportDistance(Soldier, Tile);
    if (After <= 8.0)
        return 0.0;
    Before = NearestSupportDistance(Soldier, Soldier.TileLocation);
    return FMin(18.0, 3.0 * FMax(0.0, After - FMax(8.0, Before)));
}

/** Snapshot all able teammates once, including soldiers who have spent their AP. */
static function CollectRallyPositions(XComGameState_Unit Mover, out array<TTile> Positions)
{
    local XComGameState_Unit Ally;

    Positions.Length = 0;
    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Ally)
    {
        if (Ally.ObjectID != Mover.ObjectID
            && class'APX_SquadPlanner'.static.IsLocalSoldier(Ally, Mover.GetAssociatedPlayerID())
            && Mover.IsFriendlyUnit(Ally))
            Positions.AddItem(Ally.TileLocation);
    }
}

/** Price both a stranded flank and two separated pairs. Inside support range
 * only the existing blast and separation scores should influence spacing. */
static function float SquadStretch(TTile Position, const out array<TTile> Positions)
{
    local TTile Ally;
    local float Gap, TotalGap, LargestGap;

    TotalGap = 0.0;
    LargestGap = 0.0;
    foreach Positions(Ally)
    {
        Gap = FMax(0.0, TileDistance(Position, Ally) - 10.0);
        TotalGap += Gap;
        LargestGap = FMax(LargestGap, Gap);
    }
    return 0.5 * (LargestGap + TotalGap / Max(1, Positions.Length));
}

/** Offer a detour only for material progress towards the whole formation.
 * The native path, memory and all safety checks still have to pass. */
static function float RallyGain(XComGameState_Unit Mover, TTile Destination,
    const out array<TTile> Positions, float InitialStretch, float InitialSpacing)
{
    local float Reduction;

    Reduction = InitialStretch - SquadStretch(Destination, Positions);
    if (Reduction < 1.5 || SquadPositionScore(Mover, Destination) < InitialSpacing
        || NearestSupportDistance(Mover, Destination) <= 2.0 * default.SquadAreaRiskRadiusTiles)
        return 0.0;
    return FMin(26.0, 5.0 + 3.0 * Reduction);
}

static function bool IsSupportedAdvanceStep(float StartDistance, float Distance)
{
    return Distance <= FMax(10.0, StartDistance);
}

static function bool IsSupportedAdvanceDestination(float StartDistance, float Distance)
{
    return Distance <= 10.0 || Distance < StartDistance - 0.5;
}

/** Bound the increase in exposure from the current tile to an ordinary destination.
 * The native prefix and vulnerable local travelers use the same risk scale.
 * Urgent callers may allow an increase above the ordinary limit.
 */
static function bool RoutineRouteExposureAllowed(float CurrentRisk,
    float DestinationRisk, bool bUrgent)
{
    return bUrgent
        || DestinationRisk <= CurrentRisk + FMax(12.0, CurrentRisk * 0.25);
}

static function float ScoreRouteAdvance(float CurrentCohesion, float CandidateCohesion)
{
    // Mission-marker routes need the same catch-up ordering as exploration;
    // a fixed route score otherwise lets the first soldier repeatedly lead.
    return 25.0 + FClamp(CandidateCohesion - CurrentCohesion, -6.0, 8.0);
}

// Soft preferences must not turn an already constructive legal action into
// the controller's <= 2 NoPlan stop. Never improve the underlying score, and
// never rescue an action rejected by base/opportunity scoring or hard guards.
static function float ApplyConstructiveSoftPenalty(float BaseScore, float Penalty)
{
    Penalty = FMax(0.0, Penalty);
    if (BaseScore > 2.0)
        return FMax(FMin(3.0, BaseScore), BaseScore - Penalty);
    return BaseScore - Penalty;
}

static function int AdvanceCoverLevel(XComGameState_Unit UnitState, TTile Tile, TTile GoalTile)
{
    local vector GoalLocation, TargetLocation;
    local float Angle;
    local ECoverType Cover;

    if (!UnitState.GetMyTemplate().bCanTakeCover)
        return 0;
    GoalLocation = `XWORLD.GetPositionFromTileCoordinates(GoalTile);
    TargetLocation = `XWORLD.GetPositionFromTileCoordinates(Tile);
    Cover = `XWORLD.GetCoverTypeForTarget(GoalLocation, TargetLocation, Angle);
    if (Cover == CT_Standing)
        return 2;
    if (Cover == CT_MidLevel)
        return 1;
    return 0;
}

static function float AdvanceEndpointScore(float RouteProgress, int CoverLevel)
{
    // Prefer cover when it costs only a little progress. Progress is measured
    // along the actual A* route, so a necessary detour remains useful.
    return RouteProgress * 2.0 + float(Clamp(CoverLevel, 0, 2)) * 2.5;
}

static function float FiringPositionValue(float Distance, float PreferredRange,
    bool bClearLOS, bool bFlanking, bool bHighGround)
{
    local float Value;

    // Geometry through a wall cannot justify a move to "flank" a visible unit.
    if (!bClearLOS)
        return -20.0;
    Value = -Abs(Distance - PreferredRange);
    if (bFlanking && Distance <= 15.0)
        Value += 14.0;
    if (bHighGround && Distance <= 18.0)
        Value += 5.0;
    return Value;
}

static function bool IsKnownCombatTile(TTile Tile)
{
    local FOWTileStatus FogStatus;
    local byte GameplayFlags;
    local CachedCoverAndPeekData CoverData;
    local TTile VisibilityTile;

    if (`XWORLD.IsTileOutOfRange(Tile))
        return false;
    if (class'APX_FullIntel'.default.EnableFullIntel)
        return true;
    CoverData = `XWORLD.GetCachedCoverAndPeekData(Tile);
    VisibilityTile = Tile;
    if (CoverData.bDefaultTileValid != 0)
        VisibilityTile = CoverData.DefaultVisibilityCheckTile;
    `XWORLD.GetTileFOWValue(VisibilityTile, FogStatus, GameplayFlags);
    return FogStatus != eFOWTileStatus_NeverSeen;
}

static function bool IsSafeCombatExpansion(bool bCurrentlyVisible,
    float VerticalRise, bool bHasElevatedSupport)
{
    if (!bCurrentlyVisible)
        return false;
    // Do not establish a new rooftop firing position during an active fight.
    // A squadmate already holding that level provides a known support anchor.
    return VerticalRise <= 1.0 || bHasElevatedSupport;
}

static function bool IsSupportedCombatDestination(XComGameState_Unit UnitState, TTile Tile)
{
    local XComGameState_Unit Friendly;
    local bool bVisible, bElevatedSupport;

    bVisible = class'APX_FullIntel'.static.CanPlanAtTile(UnitState, Tile);
    if (Tile.Z > UnitState.TileLocation.Z + 1)
    {
        foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Friendly)
        {
            if (Friendly.ObjectID == UnitState.ObjectID || !Friendly.IsAlive()
                || Friendly.IsIncapacitated() || Friendly.bRemovedFromPlay
                || Friendly.GetAssociatedPlayerID() != UnitState.GetAssociatedPlayerID()
                || Friendly.GetTeam() != eTeam_XCom || Friendly.IsCivilian()
                || Friendly.GetMyTemplate().bIsCosmetic)
                continue;
            if (Abs(Friendly.TileLocation.Z - Tile.Z) <= 1
                && TileDistance(Friendly.TileLocation, Tile) <= 8.0)
            {
                bElevatedSupport = true;
                break;
            }
        }
    }
    return IsSafeCombatExpansion(bVisible, float(Tile.Z - UnitState.TileLocation.Z),
        bElevatedSupport);
}

static function float OffensivePositionScore(XComGameState_Unit UnitState, TTile Tile,
    array<StateObjectReference> VisibleEnemies)
{
    local XComGameState_Unit Enemy;
    local StateObjectReference EnemyRef;
    local vector SourceLocation, EnemyLocation;
    local ECoverType Cover;
    local float Distance, Angle, Value, BestValue;
    local GameRulesCache_VisibilityInfo Visibility;
    local TTile EnemyTile;
    local bool bClearLOS;

    BestValue = -10000.0;
    SourceLocation = `XWORLD.GetPositionFromTileCoordinates(Tile);
    foreach VisibleEnemies(EnemyRef)
    {
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(EnemyRef.ObjectID));
        if (Enemy == none || !Enemy.IsAlive() || Enemy.IsIncapacitated()
            || !UnitState.IsEnemyUnit(Enemy))
            continue;
        Distance = TileDistance(Tile, Enemy.TileLocation);
        EnemyLocation = `XWORLD.GetPositionFromTileCoordinates(Enemy.TileLocation);
        Cover = `XWORLD.GetCoverTypeForTarget(SourceLocation, EnemyLocation, Angle);
        EnemyTile = Enemy.TileLocation;
        bClearLOS = `XWORLD.CanSeeTileToTile(Tile, EnemyTile, Visibility);
        Value = FiringPositionValue(Distance, default.PreferredCombatRangeTiles,
            bClearLOS, Enemy.GetMyTemplate().bCanTakeCover && Cover == CT_None,
            !UnitState.IsMeleeOnly() && Tile.Z + UnitState.GetHeightAdvantageBonusZ()
                >= EnemyTile.Z + Max(1, class'X2TacticalGameRuleset'.default.UnitHeightAdvantage));
        BestValue = FMax(BestValue, Value);
    }
    if (BestValue == -10000.0)
        return 0.0;
    return BestValue;
}

/** Subtract exposure exactly once. A caller pricing a candidate against
 * the same snapshot can pass its measured risk and avoid a second scan.
 */
static function float PositionScore(XComGameState_Unit UnitState, TTile Tile,
    TTile GoalTile, bool bCombatGoal, array<StateObjectReference> VisibleEnemies,
    optional const out array<float> MeleeThreatReaches,
    optional const out array<float> ThreatWeights, optional float MeasuredRisk = -1.0)
{
    local float Result;
    if (bCombatGoal)
        Result = OffensivePositionScore(UnitState, Tile, VisibleEnemies);
    else
        Result = -TileDistance(Tile, GoalTile) * 3.0;
    if (MeasuredRisk < 0.0)
        MeasuredRisk = ExposureRisk(UnitState, Tile, VisibleEnemies, MeleeThreatReaches, ThreatWeights);
    return Result - MeasuredRisk + SquadPositionScore(UnitState, Tile);
}

// Last-AP movement must remove a material threat, not chase a flank with no
// action left to exploit it. A blue move with two AP still leaves a response.
static function bool IsUsefulReposition(float PositionGain, float CurrentRisk,
    float CandidateRisk, int StandardAP, float MinimumGain)
{
    if (PositionGain < MinimumGain)
        return false;
    if (StandardAP < 2 && CurrentRisk - CandidateRisk < 8.0)
        return false;
    // Do not trade a safe firing position for a speculative flank.
    return CandidateRisk <= CurrentRisk + 3.0;
}

static function float ScoreCombatReposition(float PositionGain, float CurrentRisk,
    float CandidateRisk, float HealthFraction, int StandardAP)
{
    local float RiskReduction, Result;

    // The old unbounded-delta scale repeatedly scored moves at 80, even above
    // an ally's 96% kill. Position utility is a heuristic, not damage removed.
    RiskReduction = FMax(0.0, CurrentRisk - CandidateRisk);
    Result = 16.0 + FMin(14.0, FMax(0.0, PositionGain) * 0.35)
        + FMin(16.0, RiskReduction * 0.3);
    if (HealthFraction < 0.5 && RiskReduction >= 8.0)
        Result += 16.0;
    // A last-AP retreat gives up this turn's shot or reaction. In the second
    // report two healthy retreats scored 46 and displaced 46% attacks. Keep
    // ordinary escapes useful when no attack exists, while reserving the high
    // retreat priority for a wounded soldier materially reducing exposure.
    if (StandardAP < 2 && !(HealthFraction < 0.5 && RiskReduction >= 8.0))
        return FMin(26.0, Result);
    return Result;
}

// Project only the blue move's AP cost into a local copy. The stock movement
// builder applies this ordinary cost; path-cost increases are outside blue range.
// Match the native preference for specific AP types before standard points.
static function bool ActionPointsAfterBlueMove(XComGameState_Unit UnitState,
    out array<name> RemainingPoints)
{
    local XComGameState_Ability MoveAbility;
    local StateObjectReference MoveRef;
    local X2AbilityCost Cost;
    local X2AbilityCost_ActionPoints APCost;
    local int TypeIndex, PointIndex, PointCost, Consumed;

    RemainingPoints.Length = 0;
    if (UnitState == none)
        return false;
    RemainingPoints = UnitState.ActionPoints;
    MoveRef = UnitState.FindAbility('StandardMove');
    MoveAbility = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(
        MoveRef.ObjectID));
    if (MoveAbility == none || MoveAbility.GetMyTemplate() == none)
        return false;
    foreach MoveAbility.GetMyTemplate().AbilityCosts(Cost)
    {
        APCost = X2AbilityCost_ActionPoints(Cost);
        if (APCost == none || APCost.bFreeCost)
            continue;
        if (APCost.ConsumeAllPoints(MoveAbility, UnitState))
        {
            RemainingPoints.Length = 0;
            continue;
        }
        PointCost = APCost.GetPointCost(MoveAbility, UnitState);
        Consumed = 0;
        for (TypeIndex = APCost.AllowedTypes.Length - 1;
            TypeIndex >= 0 && Consumed < PointCost; --TypeIndex)
        {
            for (PointIndex = RemainingPoints.Length - 1;
                PointIndex >= 0 && Consumed < PointCost; --PointIndex)
            {
                if (RemainingPoints[PointIndex] == APCost.AllowedTypes[TypeIndex])
                {
                    RemainingPoints.Remove(PointIndex, 1);
                    ++Consumed;
                }
            }
        }
        if (Consumed < PointCost)
            return false;
    }
    return true;
}

static function bool CanAttackWithActionPoints(XComGameState_Ability Ability,
    XComGameState_Unit UnitState, const out array<name> Points)
{
    local X2AbilityCost Cost;
    local X2AbilityCost_ActionPoints APCost;
    local int TypeIndex, PointIndex, AllowedPoints;

    if (Ability == none || Ability.GetMyTemplate() == none || UnitState == none)
        return false;
    foreach Ability.GetMyTemplate().AbilityCosts(Cost)
    {
        APCost = X2AbilityCost_ActionPoints(Cost);
        if (APCost == none)
            continue;
        // bFreeCost skips consumption, but native CanAfford still checks the
        // required points. Do not grant free abilities unavailable at zero AP.
        AllowedPoints = 0;
        for (TypeIndex = 0; TypeIndex < APCost.AllowedTypes.Length; ++TypeIndex)
        {
            for (PointIndex = 0; PointIndex < Points.Length; ++PointIndex)
            {
                if (Points[PointIndex] == APCost.AllowedTypes[TypeIndex])
                    ++AllowedPoints;
            }
        }
        if (AllowedPoints < APCost.GetPointCost(Ability, UnitState))
            return false;
    }
    return true;
}

/** Compare two independent reasons to take the SAME qualified blue route.
 * The base already prices formation and the AP opportunity. The second
 * valuation counts at most one avoided shared hit, at a discount to an
 * announced detonation. Retain the higher value, never add both savings.
 */
static function float RepeatGrenadeScore(float BaseScore, float SharedBefore, float SharedAfter,
    float Health, float LostAttack, float Cost, float ExtraRisk)
{
    local float Alternative;

    if (BaseScore <= 2.0 || SharedBefore <= 0.0 || SharedAfter != 0.0 || Health <= 0.0
        || Cost <= 0.0 || ExtraRisk < 0.0 || ExtraRisk > 8.0)
        return BaseScore;
    Alternative = 0.9 * ScoreDetonationExit(SharedBefore, Health, 0.0, Cost, ExtraRisk)
        - FMax(0.0, LostAttack);
    return FMax(BaseScore, FMin(72.0, Alternative));
}

/** Extra checks can only deny the new preference. Use the existing path,
 * current mobility and shared inspection counters. No new path or attack
 * search. A verified blue cost does not certify LOS after moving.
 */
private static function bool CheckRepeatRoute(XComGameState_Unit Soldier, XGUnit Visualizer,
    const out array<TTile> Path, float StartSupport, APX_RepeatGrenadeRisk PairRisk,
    out int Concealment, out int CoverChecks, APX_ExplosiveCoverKnowledge ExplosionSnapshot,
    out float Cost, out float ExtraRisk, out string Reason)
{
    local X2ReachableTilesCache Cache;
    local TTile Origin, Destination;
    local float MaxCost;

    Reason = "cache";
    if (Visualizer == none || Visualizer.m_kReachableTilesCache == none || Path.Length < 2)
        return false;
    Cache = Visualizer.m_kReachableTilesCache;
    Cache.GetCacheOriginAndMaxCost(Origin, MaxCost);
    MaxCost = FMin(MaxCost, Visualizer.GetMobility());
    Destination = Path[Path.Length - 1];
    if (Origin != Soldier.TileLocation || Path[0] != Origin || MaxCost <= 0.0
        || Origin == Destination || !Cache.IsTileReachable(Destination))
        return false;
    Reason = "support";
    if (!IsSupportedAdvanceDestination(StartSupport, NearestSupportDistance(Soldier, Destination))
        || !CheckSupportedBlueSteps(Soldier, Cache, Path, MaxCost, StartSupport, PairRisk.Delayed, Reason))
        return false;
    Cost = Cache.GetPathCostToTile(Destination);
    if (!CheckTimedObjectPath(Soldier, Path, ExtraRisk, Concealment, CoverChecks, ExplosionSnapshot, Reason))
        return false;
    Reason = "changed";
    return PairRisk.IsCurrent() && Soldier.IsAbleToAct() && HasLegalMove(Soldier);
}

/** Price separation only for the witnessed group, with current visible
 * geometry. A different partner at risk means no separation credit.
 * Append the local reason even when the ordinary route keeps its value.
 */
private static function float CompareRepeatGrenadeMove(APX_RepeatGrenadeRisk PairRisk,
    XComGameState_Unit Soldier, XGUnit Visualizer, const out array<TTile> Path,
    float BaseScore, float AttackNow, float AttackAfter, float StartSupport,
    float CurrentRisk, float EndRisk, out int Concealment, out int CoverChecks,
    APX_ExplosiveCoverKnowledge ExplosionSnapshot, out string MoveDiagnostic)
{
    local int Impact;
    local float Before, After, Cost, Health, LostAttack, ExtraRisk, Result;
    local string Reason;

    if (Path.Length < 2 || !PairRisk.ReadExposure(Soldier, Path[Path.Length - 1], Before, After, Impact))
        return BaseScore;
    Result = BaseScore;
    LostAttack = FMax(0.0, AttackNow - AttackAfter);
    if (Before <= 0.0)
        Reason = "no_shared_origin";
    else if (After > 0.0)
        Reason = "still_shared";
    else if (BaseScore <= 2.0 || EndRisk > CurrentRisk)
        Reason = "base_or_exposure";
    else if (CheckRepeatRoute(Soldier, Visualizer, Path, StartSupport, PairRisk, Concealment,
        CoverChecks, ExplosionSnapshot, Cost, ExtraRisk, Reason))
    {
        Health = Soldier.GetCurrentStat(eStat_HP) + Soldier.GetCurrentStat(eStat_ShieldHP);
        Result = RepeatGrenadeScore(BaseScore, Before, After, Health, LostAttack, Cost, ExtraRisk);
        Reason = "ordinary_value";
        if (Result > BaseScore)
            Reason = "separate";
    }
    MoveDiagnostic = MoveDiagnostic @ "repeat_impact=" $ Impact @ "shared_before=" $ Before
        @ "shared_after=" $ After @ "repeat_reason=" $ Reason @ "lost_attack_ap=" $ LostAttack
        @ "repeat_base=" $ BaseScore @ "repeat_value=" $ Result;
    return Result;
}

/** Compare current legal ranged attacks before and after the projected blue AP spend.
 * Optional pairs hold the two most valuable distinct affordable offers for
 * later endpoint checks. The wounded comparison observes the whole priced
 * set in this pass. Do not query another cache or modify live AP.
 */
static function GetMoveAttackOptions(XComGameState_Unit UnitState,
    const out array<StateObjectReference> VisibleEnemies,
    out float BestNow, out float BestAfterMove, optional APX_WoundedShots Lines,
    optional out XComGameState_Ability RetainedAbility,
    optional out XComGameState_Unit RetainedTarget, optional out float BackupAfterMove,
    optional out XComGameState_Ability BackupAbility, optional out XComGameState_Unit BackupTarget)
{
    local GameRulesCache_Unit Cache;
    local AvailableAction Candidate;
    local AvailableTarget Target;
    local XComGameState_Ability Ability;
    local X2AbilityTemplate Template;
    local XComGameState_Unit TargetUnit;
    local array<name> RemainingPoints;
    local float Value;
    local bool bAffordableAfterMove;
    local int Slot;

    BestNow = 0.0;
    BestAfterMove = 0.0;
    RetainedAbility = none;
    RetainedTarget = none;
    BackupAfterMove = 0.0;
    BackupAbility = none;
    BackupTarget = none;
    if (UnitState == none || `TACTICALRULES == none || VisibleEnemies.Length == 0
        || !ActionPointsAfterBlueMove(UnitState, RemainingPoints)
        || !`TACTICALRULES.GetGameRulesCache_Unit(UnitState.GetReference(), Cache))
        return;
    if (Lines != none)
        Lines.Begin(UnitState, Cache);
    foreach Cache.AvailableActions(Candidate)
    {
        if (!Candidate.bInputTriggered || Candidate.AvailableCode != 'AA_Success'
            || Candidate.bFreeAim)
            continue;
        Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Candidate.AbilityObjectRef.ObjectID));
        if (Lines != none && Candidate.AvailableTargets.Length > 0
            && (Ability == none || Ability.OwnerStateObject.ObjectID != UnitState.ObjectID))
            Lines.MarkPartial();
        if (Ability == none || Ability.OwnerStateObject.ObjectID != UnitState.ObjectID
            || class'APX_CombatPlanner'.default.AttackAbilities.Find(Ability.GetMyTemplateName()) == INDEX_NONE)
            continue;
        Template = Ability.GetMyTemplate();
        if (Lines != none && (Template == none || Template.AbilityToHitCalc == none))
            Lines.MarkPartial();
        if (Template == none || Template.AbilityToHitCalc == none
            || Template.AbilityToHitCalc.IsA('X2AbilityToHitCalc_StandardMelee')
            || (Template.TargetingMethod != none && Template.TargetingMethod.default.ProvidesPath)
            || (Template.AbilityTargetStyle != none && Template.AbilityTargetStyle.IsA('X2AbilityTarget_MovingMelee')))
            continue;
        if (Template.AbilityMultiTargetStyle != none
            && !Template.AbilityMultiTargetStyle.IsA('X2AbilityMultiTarget_Volt')
            && !Template.AbilityMultiTargetStyle.IsA('X2AbilityMultiTarget_BurstFire'))
            continue;
        bAffordableAfterMove = CanAttackWithActionPoints(Ability, UnitState, RemainingPoints);
        Slot = INDEX_NONE;
        foreach Candidate.AvailableTargets(Target)
        {
            ++Slot;
            TargetUnit = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Target.PrimaryTarget.ObjectID));
            if (Lines != none && bAffordableAfterMove && TargetUnit == none)
                Lines.MarkPartial();
            if (!class'APX_CombatPlanner'.static.IsVisibleHostile(UnitState, TargetUnit, VisibleEnemies)
                || !class'APX_CombatPlanner'.static.AdditionalTargetsAreSafe(UnitState, Target, VisibleEnemies))
                continue;
            Value = class'APX_CombatPlanner'.static.ScoreAttack(Ability, Target, TargetUnit);
            if (Lines != none && Value > BestNow)
            {
                Lines.LostTarget = none;
                if (!bAffordableAfterMove && Target.AdditionalTargets.Length == 0
                    && Ability.GetMyTemplateName() == 'StandardShot')
                    Lines.LostTarget = TargetUnit;
            }
            BestNow = FMax(BestNow, Value);
            if (Lines != none && bAffordableAfterMove && Value > 0.0)
                Lines.Note(Ability, TargetUnit, Slot, Value, Candidate);
            if (bAffordableAfterMove && Value > BestAfterMove)
            {
                if (Ability != RetainedAbility || TargetUnit != RetainedTarget)
                {
                    BackupAfterMove = BestAfterMove;
                    BackupAbility = RetainedAbility;
                    BackupTarget = RetainedTarget;
                }
                BestAfterMove = Value;
                RetainedAbility = Ability;
                RetainedTarget = TargetUnit;
            }
            else if (bAffordableAfterMove && Value > BackupAfterMove
                && (Ability != RetainedAbility || TargetUnit != RetainedTarget))
            {
                BackupAfterMove = Value;
                BackupAbility = Ability;
                BackupTarget = TargetUnit;
            }
        }
    }
}

static function float MoveOpportunityPenalty(float BestNow, float BestAfterMove,
    float HealthFraction, float RiskReduction)
{
    // Preserve the existing emergency escape for a wounded, exposed soldier.
    if (HealthFraction < 0.5 && RiskReduction >= 8.0)
        return 0.0;
    return FMax(0.0, BestNow - BestAfterMove);
}

// Rescue is distinct from an ordinary firing-position move. The downed own
// squadmate is the destination anchor; live-squad spacing must not exclude
// every approach to a casualty who fell behind. Risk still reduces its value.
static function float ScoreRescueApproach(bool bCanTreatNow, float Progress,
    float CurrentRisk, float DestinationRisk, float HealthFraction, int BleedingTurns)
{
    local float Value, Increase;

    if (!bCanTreatNow && (Progress < 2.0 || BleedingTurns <= 1))
        return -10000.0;
    Value = 180.0;
    if (bCanTreatNow)
        Value = 260.0;
    Value += FMin(12.0, FMax(0.0, Progress) * 2.0);
    Value += float(Clamp(3 - BleedingTurns, 0, 2)) * 8.0;
    Increase = FMax(0.0, DestinationRisk - CurrentRisk);
    Value -= DestinationRisk * 0.15 + Increase * (2.0 - FClamp(HealthFraction, 0.0, 1.0));
    if (HealthFraction <= 0.45 && Increase > 0.0)
        Value -= 60.0;
    return Value;
}

static function bool ChooseRescueMove(XComGameState_Unit UnitState,
    out array<TTile> Path, out float Score, out int PatientID)
{
    local XComGameState_Unit Patient;
    local XComGameState_Ability Stabilize;
    local XGUnit Visualizer;
    local array<TTile> Tiles, CandidatePath;
    local array<name> RemainingPoints;
    local array<StateObjectReference> VisibleEnemies;
    local array<float> MeleeThreatReaches;
    local array<float> ThreatWeights;
    local TTile Tile, ClosestTile;
    local int Sample, SampleCount, TileIndex, NeighborIndex, PathIndex, Turns;
    local float Cost, Distance, CandidateDistance, CurrentRisk, Risk, Value, HealthFraction;
    local bool bCanTreatNow, bSafe;

    Path.Length = 0;
    Score = 0.0;
    PatientID = 0;
    if (UnitState == none || !UnitState.IsAbleToAct() || !HasLegalMove(UnitState)
        || !ActionPointsAfterBlueMove(UnitState, RemainingPoints))
        return false;
    Visualizer = XGUnit(UnitState.GetVisualizer());
    if (Visualizer == none || Visualizer.m_kReachableTilesCache == none)
        return false;
    Visualizer.m_kReachableTilesCache.UpdateTileCacheIfNeeded();
    Visualizer.m_kReachableTilesCache.GetAllPathableTiles(Tiles, Visualizer.GetMobility());
    if (Tiles.Length == 0)
        return false;
    GetVisibleThreats(UnitState, VisibleEnemies);
    GetMeleeThreatReaches(UnitState, VisibleEnemies, MeleeThreatReaches);
    GetThreatWeights(UnitState, VisibleEnemies, ThreatWeights);
    CurrentRisk = ExposureRisk(UnitState, UnitState.TileLocation, VisibleEnemies, MeleeThreatReaches, ThreatWeights);
    HealthFraction = UnitState.GetCurrentStat(eStat_HP) / FMax(1.0, UnitState.GetMaxStat(eStat_HP));
    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Patient)
    {
        Stabilize = class'APX_CombatPlanner'.static.GetReadyStabilizeAbility(UnitState, Patient);
        if (Stabilize == none || !CanAttackWithActionPoints(Stabilize, UnitState, RemainingPoints))
            continue;
        Turns = Patient.GetBleedingOutTurnsRemaining();
        Distance = TileDistance(UnitState.TileLocation, Patient.TileLocation);
        ClosestTile = Visualizer.m_kReachableTilesCache.GetClosestReachableDestination(Patient.TileLocation);
        SampleCount = Min(Tiles.Length + 9, Clamp(default.MaxCandidateTiles, 1, 96));
        for (Sample = 0; Sample < SampleCount; ++Sample)
        {
            // Include native closest and adjacent treatment positions before
            // sampling the larger tile set. Do not use an occupied body tile
            // as though it were automatically a legal movement destination.
            if (Sample == 0)
                Tile = ClosestTile;
            else if (Sample < 9)
            {
                NeighborIndex = Sample - 1;
                if (NeighborIndex >= 4)
                    ++NeighborIndex;
                Tile = Patient.TileLocation;
                Tile.X += NeighborIndex % 3 - 1;
                Tile.Y += NeighborIndex / 3 - 1;
            }
            else
            {
                TileIndex = (Sample - 9) * Max(0, Tiles.Length - 1) / Max(1, SampleCount - 10);
                Tile = Tiles[TileIndex];
            }
            Cost = Visualizer.m_kReachableTilesCache.GetPathCostToTile(Tile);
            if (Tile == UnitState.TileLocation || Cost < 0.0 || Cost > Visualizer.GetMobility()
                || !IsKnownCombatTile(Tile)
                || !class'X2TacticalVisibilityHelpers'.static.CanSquadSeeLocation(
                    UnitState.ControllingPlayer.ObjectID, Tile))
                continue;
            bCanTreatNow = class'APX_CombatPlanner'.static.CanStabilizeFromTile(
                UnitState, Patient, Stabilize, Tile);
            CandidateDistance = TileDistance(Tile, Patient.TileLocation);
            Risk = ExposureRisk(UnitState, Tile, VisibleEnemies, MeleeThreatReaches, ThreatWeights);
            Value = ScoreRescueApproach(bCanTreatNow, Distance - CandidateDistance,
                CurrentRisk, Risk, HealthFraction, Turns) - Cost * 0.25;
            if (Value <= Score)
                continue;
            CandidatePath.Length = 0;
            if (!Visualizer.m_kReachableTilesCache.BuildPathToTile(Tile, CandidatePath)
                || CandidatePath.Length < 2)
                continue;
            bSafe = true;
            for (PathIndex = 1; PathIndex < CandidatePath.Length; ++PathIndex)
            {
                if (class'APX_HazardKnowledge'.static.HasBlockingHazard(UnitState, CandidatePath[PathIndex])
                    || !IsKnownCombatTile(CandidatePath[PathIndex])
                    || !class'X2TacticalVisibilityHelpers'.static.CanSquadSeeLocation(
                        UnitState.ControllingPlayer.ObjectID, CandidatePath[PathIndex]))
                {
                    bSafe = false;
                    break;
                }
            }
            if (bSafe)
            {
                Path = CandidatePath;
                Score = Value;
                PatientID = Patient.ObjectID;
            }
        }
    }
    return Path.Length > 1;
}

// Non-bleeding urgent healing (NOT stabilization). A current native target
// still goes through CombatPlanner; only lack of an in-range target may
// produce one safe, native-blue reposition, with a *new* AA/cache on the
// following Controller decision. Remote Gremlin -1 range never induces a
// guessed "move closer" goal.
static function bool ChooseMedicalMove(XComGameState_Unit UnitState,
    out array<TTile> Path, out float Score, out int PatientID,
    optional out int RemainingCoverChecks,
    optional out int RemainingConcealmentChecks,
    optional out int RemainingMedicalSamples,
    optional APX_ExplosiveCoverKnowledge ExplosionSnapshot)
{
    local XComGameState_Unit Patient;
    local StateObjectReference AbilityRef;
    local XComGameState_Ability Heal;
    local XComGameState_BattleData Battle;
    local XGUnit Visualizer;
    local array<TTile> Tiles, CandidatePath;
    local array<name> AfterBluePoints;
    local array<StateObjectReference> Enemies;
    local array<float> Reaches, Weights;
    local TTile Tile, Closest;
    local float Cost, CurrentRisk, Risk, StartSupport, PatientFraction;
    local float MedicFraction, Progress, Value, AreaPenalty, CoverRisk;
    local float CurrentPositionScore, CurrentDistance;
    local int Scanned, Sample, Index, Neighbor, Step, Count, Ready, Patients;
    local bool bRelevant, bUrgentStatus, bSafe;
    local string ConcealmentReason;

    Path.Length = 0;
    Score = -10000.0;
    PatientID = 0;
    if (UnitState == none || !UnitState.IsAbleToAct()
        || UnitState.NumActionPoints() < 2
        || UnitState.NumActionPoints('standard') < 2
        || !HasLegalMove(UnitState)
        || !ActionPointsAfterBlueMove(UnitState, AfterBluePoints)
        || class'APX_MedicalApproach'.static.HasUrgentNativeHealNow(UnitState)
        || HasActiveMissionDeadline() || HasBleedingSquadmate(UnitState)
        || ShouldEvacuate(UnitState)
        || class'APX_HazardKnowledge'.static.NeedsPoisonEscape(UnitState))
        return false;
    Battle = XComGameState_BattleData(`XCOMHISTORY.GetSingleGameStateObjectForClass(
        class'XComGameState_BattleData', true));
    if (Battle == none || Battle.MapData.ActiveMission.sType == "SabotageTransmitter")
        return false;
    Visualizer = XGUnit(UnitState.GetVisualizer());
    if (Visualizer == none || Visualizer.m_kReachableTilesCache == none)
        return false;
    Visualizer.m_kReachableTilesCache.UpdateTileCacheIfNeeded();
    Visualizer.m_kReachableTilesCache.GetAllPathableTiles(Tiles, Visualizer.GetMobility());
    if (Tiles.Length == 0)
        return false;
    GetVisibleThreats(UnitState, Enemies);
    GetMeleeThreatReaches(UnitState, Enemies, Reaches);
    GetThreatWeights(UnitState, Enemies, Weights);
    CurrentRisk = ExposureRisk(UnitState, UnitState.TileLocation,
        Enemies, Reaches, Weights);
    CurrentPositionScore = SquadPositionScore(UnitState, UnitState.TileLocation);
    StartSupport = NearestSupportDistance(UnitState, UnitState.TileLocation);
    MedicFraction = UnitState.GetCurrentStat(eStat_HP)
        / FMax(1.0, UnitState.GetMaxStat(eStat_HP));
    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Patient)
    {
        if (++Scanned > 128)
            return false;
        if (!class'APX_MedicalApproach'.static.IsLiveSquadPatient(UnitState, Patient))
            continue;
        if (++Patients > 16)
            return false;
        PatientFraction = Patient.GetCurrentStat(eStat_HP)
            / FMax(1.0, Patient.GetMaxStat(eStat_HP));
        CurrentDistance = TileDistance(UnitState.TileLocation, Patient.TileLocation);
        foreach UnitState.Abilities(AbilityRef)
        {
            Heal = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(
                AbilityRef.ObjectID));
            if (Heal == none || (Heal.GetMyTemplateName() != 'MedikitHeal'
                && Heal.GetMyTemplateName() != 'NanoMedikitHeal'
                && Heal.GetMyTemplateName() != 'GremlinHeal'))
                continue;
            // Count only the three source-audited *actual medical*
            // abilities, not hundreds of unrelated shots/perks.
            if (++Ready > 64)
                return false;
            if (!class'APX_MedicalApproach'.static.IsReadyForApproach(
                UnitState, Patient, Heal)
                || !CanAttackWithActionPoints(Heal, UnitState, AfterBluePoints)
                || class'APX_MedicalApproach'.static.HasNativeTargetNow(
                    UnitState, Patient, Heal))
                continue;
            bRelevant = class'APX_MedicalApproach'.static.HasRemovableEffect(
                Heal, Patient);
            // Removal in a still-poisonous cloud is not durable: the
            // patient's own native escape must preempt a detox-only trip.
            bUrgentStatus = bRelevant && Patient.IsPoisoned()
                && !class'APX_HazardKnowledge'.static.NeedsPoisonEscape(Patient);
            if (PatientFraction > 0.45 && !bUrgentStatus)
                continue;
            Closest = Visualizer.m_kReachableTilesCache.GetClosestReachableDestination(
                Patient.TileLocation);
            Count = Min(Tiles.Length + 9, 64);
            for (Sample = 0; Sample < Count; ++Sample)
            {
                // One combined decision budget, not 64 × every patient ×
                // all medical abilities. Preserve a fully checked safe
                // candidate as a non-forced option when the budget ends.
                if (RemainingMedicalSamples <= 0)
                    return Path.Length > 1;
                RemainingMedicalSamples = class'APX_MedicalApproach'.static.RemainingApproachSamples(
                    RemainingMedicalSamples);
                if (Sample == 0)
                    Tile = Closest;
                else if (Sample < 9)
                {
                    Neighbor = Sample - 1;
                    if (Neighbor >= 4)
                        ++Neighbor;
                    Tile = Patient.TileLocation;
                    Tile.X += Neighbor % 3 - 1;
                    Tile.Y += Neighbor / 3 - 1;
                }
                else
                {
                    Index = (Sample - 9) * Max(0, Tiles.Length - 1) / Max(1, Count - 10);
                    Tile = Tiles[Index];
                }
                if (Tile == UnitState.TileLocation
                    || !Visualizer.m_kReachableTilesCache.IsTileReachable(Tile))
                    continue;
                Cost = Visualizer.m_kReachableTilesCache.GetPathCostToTile(Tile);
                if (Cost < 0.0 || Cost > Visualizer.GetMobility()
                    || !IsKnownCombatTile(Tile)
                    || !IsSupportedCombatDestination(UnitState, Tile)
                    || !class'X2TacticalVisibilityHelpers'.static.CanSquadSeeLocation(
                        UnitState.ControllingPlayer.ObjectID, Tile)
                    || !IsSupportedAdvanceDestination(StartSupport,
                        NearestSupportDistance(UnitState, Tile))
                    || !class'APX_MedicalApproach'.static.CanTreatFromTile(
                        UnitState, Patient, Heal, Tile))
                    continue;
                Risk = ExposureRisk(UnitState, Tile, Enemies, Reaches, Weights);
                if (Risk > CurrentRisk + 3.0)
                    continue;
                AreaPenalty = FMax(0.0, CurrentPositionScore
                    - SquadPositionScore(UnitState, Tile));
                Progress = CurrentDistance - TileDistance(Tile, Patient.TileLocation);
                Value = class'APX_MedicalApproach'.static.ScoreMedicalApproach(
                    true, Patient.IsBleedingOut(), PatientFraction, bUrgentStatus,
                    Progress, CurrentRisk, Risk, MedicFraction, Cost, AreaPenalty);
                if (Value <= Score)
                    continue;
                CandidatePath.Length = 0;
                if (!Visualizer.m_kReachableTilesCache.BuildPathToTile(Tile, CandidatePath)
                    || CandidatePath.Length < 2 || CandidatePath.Length > 48
                    || CandidatePath[0] != UnitState.TileLocation
                    || CandidatePath[CandidatePath.Length - 1] != Tile
                    || class'APX_ConcealmentPlanner'.static.InspectPathRisk(
                        UnitState, CandidatePath, ConcealmentReason, RemainingConcealmentChecks))
                    continue;
                bSafe = true;
                for (Step = 1; Step < CandidatePath.Length; ++Step)
                {
                    if (class'APX_HazardKnowledge'.static.HasBlockingHazard(
                            UnitState, CandidatePath[Step])
                        || !IsKnownCombatTile(CandidatePath[Step])
                        || !class'X2TacticalVisibilityHelpers'.static.CanSquadSeeLocation(
                            UnitState.ControllingPlayer.ObjectID, CandidatePath[Step])
                        || !IsSupportedAdvanceStep(StartSupport,
                            NearestSupportDistance(UnitState, CandidatePath[Step]))
                        || ExposureRisk(UnitState, CandidatePath[Step],
                            Enemies, Reaches, Weights) > CurrentRisk + 3.0)
                    {
                        bSafe = false;
                        break;
                    }
                    CoverRisk = class'APX_ExplosiveCoverKnowledge'.static.InspectRiskAtTile(
                        UnitState, CandidatePath[Step], Enemies, RemainingCoverChecks, ExplosionSnapshot);
                    if (CoverRisk > 0.0)
                    {
                        bSafe = false;
                        break;
                    }
                }
                if (bSafe)
                {
                    Path = CandidatePath;
                    Score = Value;
                    PatientID = Patient.ObjectID;
                }
            }
        }
    }
    return Path.Length > 1;
}

/** Allow X4 route recovery for an actionable planter with two standard AP and no urgent squad duty. */
static function bool CanAttemptSabotageRecovery(bool bSabotageCC,
    bool bOwnedPlantAbility, bool bImmediateContact, bool bBleeding,
    bool bEvacuating, bool bLegalBlue, int StandardAP)
{
    return bSabotageCC && bOwnedPlantAbility && !bImmediateContact
        && !bBleeding && !bEvacuating && bLegalBlue && StandardAP >= 2;
}

// Only a modest, auditable cohesion expansion is permitted when there is
// no current visible contact and the full native route is independently
// certified Clear. Rear soldiers can catch up in their next own decision.
static function bool IsRecoveryFormationAllowed(float StartDistance,
    float NewDistance)
{
    return NewDistance <= FMin(14.0, FMax(10.0, StartDistance + 4.0));
}

/** Rank safe blue routes by objective progress, exposure and the loss of squad support. */
static function float ScoreSabotageRecovery(float BeforeDistance,
    float AfterDistance, float CurrentRisk, float EndRisk,
    float FormationLoss, bool bCurrentRouteClear, bool bFullRouteSafe)
{
    local float Progress, Value;

    Progress = BeforeDistance - AfterDistance;
    if (!bCurrentRouteClear || !bFullRouteSafe || BeforeDistance <= 0.5)
        return -10000.0;
    if (Progress < 1.0 || EndRisk > CurrentRisk + 3.0)
        return -10000.0;
    Value = 24.0 + FMin(14.0, Progress * 3.0);
    Value -= FMax(0.0, EndRisk - CurrentRisk) * 0.5;
    Value -= FMin(24.0, FMax(0.0, FormationLoss)) * 0.25;
    return Value;
}

/**
 * Rank only a tile that appears on an actual bounded stock A* route to the
 * verified X4 socket. A route may legitimately move temporarily farther
 * from its goal in Euclidean distance to go around a wall.
 * @param PathIndex Index of this waypoint on a stock X2PathSolver route.
 * @param CurrentRisk Exposure on the soldier's real current tile.
 * @param EndRisk Exposure of the currently native-reachable blue endpoint.
 * @param FormationLoss Optional penalty; never lifts a hard support veto.
 * @param bCurrentRouteClear Native current contact snapshot must be Clear.
 * @param bFullRouteSafe Every tile on the *blue prefix* has passed checks.
 * @return Estimated single-blue value, never future move/plant legality.
 */
static function float ScoreSabotageAStarDetour(int PathIndex,
    float CurrentRisk, float EndRisk, float FormationLoss,
    bool bCurrentRouteClear, bool bFullRouteSafe)
{
    local float Value;

    if (!bCurrentRouteClear || !bFullRouteSafe || PathIndex <= 0)
        return -10000.0;
    if (EndRisk > CurrentRisk + 3.0)
        return -10000.0;
    Value = 22.0 + FMin(14.0, PathIndex * 2.0);
    Value -= FMax(0.0, EndRisk - CurrentRisk) * 0.5;
    Value -= FMin(24.0, FMax(0.0, FormationLoss)) * 0.25;
    return Value;
}

/**
 * Accept an advisory stock A* path only when it matches exact current and
 * verified socket tiles; never treat a partial or enormous path as a route.
 * This does NOT validate future AI states or the path after the first blue.
 * @return True only for a bounded complete geometry-to-goal trace.
 */
static function bool HasVerifiedX4AStarGeometry(int NativeGoalStatus,
    int PathLength, bool bSourceIsCurrent, bool bEndIsVerified)
{
    return NativeGoalStatus > 0 && PathLength >= 2 && PathLength <= 256
        && bSourceIsCurrent && bEndIsVerified;
}

/** Visit the deepest sampled prefix first. Index zero denotes a non-A* sample. */
static function int SabotageAStarSampleIndex(int Sample, int PrefixTiles)
{
    if (Sample < 0 || Sample >= PrefixTiles)
        return 0;
    return PrefixTiles - Sample;
}

/**
 * A Clear contact assessment has to inspect every detector on every moved
 * tile. Skip impossible certifications before consuming cover/LOS checks.
 */
static function bool HasSabotageContactScanBudget(int MovedTiles, int DetectorsPerTile,
    int RemainingDetectors, int RemainingTiles, int RemainingLOS)
{
    return MovedTiles > 0 && RemainingDetectors > 0 && RemainingLOS > 0
        && RemainingTiles >= MovedTiles
        && RemainingDetectors >= MovedTiles * DetectorsPerTile;
}

/** Check one tile in native evaluation order. Increment just its first failed check.
 * On a known, hazard-free, supported tile, return its exposure through Risk for scoring.
 */
static function bool InspectSabotageStep(XComGameState_Unit Soldier, TTile Tile,
    float CurrentRisk, float StartSupport, const out array<StateObjectReference> KnownEnemies,
    const out array<float> Reaches, const out array<float> Weights, out float Risk,
    out SabotageStepRejections Failures)
{
    if (!IsKnownCombatTile(Tile))
    {
        ++Failures.UnknownTile;
        return false;
    }
    if (class'APX_HazardKnowledge'.static.HasBlockingHazard(Soldier, Tile))
    {
        ++Failures.Hazard;
        return false;
    }
    if (!IsRecoveryFormationAllowed(StartSupport, NearestSupportDistance(Soldier, Tile)))
    {
        ++Failures.Support;
        return false;
    }
    Risk = ExposureRisk(Soldier, Tile, KnownEnemies, Reaches, Weights);
    if (Risk <= CurrentRisk + 3.0)
        return true;
    ++Failures.Exposure;
    return false;
}

/** Build an affordable native blue path with exact endpoints. Inspect its destination
 * before its intervening tiles. Each rejected path increments exactly one counter.
 * Failed calls may leave path data, which the caller must discard.
 */
static function bool BuildSabotageRecoveryPath(XComGameState_Unit Soldier, XGUnit Visualizer,
    TTile Tile, float CurrentRisk, float StartSupport, const out array<StateObjectReference> KnownEnemies,
    const out array<float> Reaches, const out array<float> Weights, out array<TTile> CandidatePath,
    out float EndRisk, out SabotagePathRejections Failures)
{
    local int PathIndex;
    local float Cost, StepRisk;

    CandidatePath.Length = 0;
    if (!Visualizer.m_kReachableTilesCache.IsTileReachable(Tile))
    {
        ++Failures.Unreachable;
        return false;
    }
    Cost = Visualizer.m_kReachableTilesCache.GetPathCostToTile(Tile);
    if (Cost < 0.0 || Cost > Visualizer.GetMobility())
    {
        ++Failures.Cost;
        return false;
    }
    if (!InspectSabotageStep(Soldier, Tile, CurrentRisk, StartSupport, KnownEnemies,
        Reaches, Weights, EndRisk, Failures.Endpoint))
        return false;
    if (!Visualizer.m_kReachableTilesCache.BuildPathToTile(Tile, CandidatePath)
        || CandidatePath.Length < 2 || CandidatePath.Length > 48
        || CandidatePath[0] != Soldier.TileLocation
        || CandidatePath[CandidatePath.Length - 1] != Tile)
    {
        ++Failures.Geometry;
        return false;
    }
    for (PathIndex = 1; PathIndex < CandidatePath.Length - 1; ++PathIndex)
    {
        if (!InspectSabotageStep(Soldier, CandidatePath[PathIndex], CurrentRisk,
            StartSupport, KnownEnemies, Reaches, Weights, StepRisk, Failures.Step))
            return false;
    }
    return true;
}

/** Append the first-failure counts for this soldier's scan to its existing recovery log line. */
static function string SabotagePathRejectionFields(const out SabotagePathRejections Failures)
{
    return "|native_unreachable=" $ Failures.Unreachable
        $ "|native_cost=" $ Failures.Cost
        $ "|native_geometry=" $ Failures.Geometry
        $ "|endpoint_unknown=" $ Failures.Endpoint.UnknownTile
        $ "|endpoint_hazard=" $ Failures.Endpoint.Hazard
        $ "|endpoint_support=" $ Failures.Endpoint.Support
        $ "|endpoint_exposure=" $ Failures.Endpoint.Exposure
        $ "|step_unknown=" $ Failures.Step.UnknownTile
        $ "|step_hazard=" $ Failures.Step.Hazard
        $ "|step_support=" $ Failures.Step.Support
        $ "|step_exposure=" $ Failures.Step.Exposure;
}

/** Choose one native blue move toward X4 when normal squad planning has exhausted its options.
 * Path and Score describe the best verified proposal. Inspection budgets are shared across the decision.
 * Only movement is proposed here. The next decision rechecks native AP and the PlantBomb target.
 */
static function bool ChooseSabotageCCRecoveryMove(XComGameState_Unit Soldier,
    out array<TTile> Path, out float Score, out string Reason,
    const out array<StateObjectReference> ContactUnits,
    const out array<StateObjectReference> ContactInteractives,
    bool bSnapshotComplete, string SnapshotReason,
    out int RemainingContactDetectors, out int RemainingContactTiles,
    out int RemainingContactLOS, out int RemainingCoverChecks,
    out int RemainingConcealmentChecks, out int RemainingTempoCoverChecks,
    optional const out array<TTile> VisitedEndpoints,
    optional APX_ExplosiveCoverKnowledge ExplosionSnapshot)
{
    local XComGameState_BattleData BattleData;
    local XGUnit Visualizer;
    local array<StateObjectReference> KnownEnemies, Immediate;
    local array<float> Reaches, Weights;
    local array<TTile> Tiles, CandidatePath, GoalAStarPath, CheckedEndpoints;
    local TTile Tile, GoalTile, Closest;
    local int Index, Sample, Count, Cleared, Rejected, ContactStatus;
    local int RouteSamples, RouteIndex, UniformSample, UniformCount;
    local SabotagePathRejections NativeRejections;
    local int RejectedNativePath, RejectedConcealment, RejectedExplosive;
    local int RejectedContact, AcceptedDetours, SkippedNoProgress, SkippedVisited;
    local int RejectedBudget, ContactDetectorsBefore, TempoCoverBefore, DetectorsPerTile;
    local bool bVerifiedAStar;
    local int NativePlantStatus;
    local string NativePlantReason;
    local float Progress, CurrentDistance, CurrentRisk, EndRisk;
    local float StartSupport, FormationLoss, CandidateScore;
    local string ContactReason, ConcealmentReason;

    Path.Length = 0;
    Score = -10000.0;
    Reason = "missing_native_context";
    if (Soldier == none || `XCOMHISTORY == none || `XWORLD == none)
        return false;
    BattleData = XComGameState_BattleData(`XCOMHISTORY.GetSingleGameStateObjectForClass(
        class'XComGameState_BattleData', true));
    if (BattleData == none)
        return false;
    GetImmediateThreats(Soldier, Immediate);
    if (!CanAttemptSabotageRecovery(
        BattleData.MapData.ActiveMission.sType == "SabotageCC",
        Soldier.FindAbility('Interact_PlantBomb').ObjectID > 0,
        Immediate.Length > 0, HasBleedingSquadmate(Soldier),
        ShouldEvacuate(Soldier), HasLegalMove(Soldier),
        Soldier.NumActionPoints('standard')))
    {
        Reason = "not_safe_or_not_ready_for_recovery";
        return false;
    }
    // This resolver only considers X4 geometry or the public mission marker.
    // A generic mission goal can instead refer to a civilian or unrelated glint.
    if (!FindBerserkerSabotageGoal(Soldier, BattleData, GoalTile,
        NativePlantReason, NativePlantStatus, GoalAStarPath))
    {
        if (NativePlantStatus < 0)
            Reason = "native_plant_already_consumed";
        else
            Reason = "no_verified_actor_or_mission_marker";
        return false;
    }
    if (NativePlantStatus == 0 && TileDistance(Soldier.TileLocation, GoalTile) <= 3.0)
    {
        Reason = "unverified_nearby_marker_no_native_target";
        return false;
    }
    Visualizer = XGUnit(Soldier.GetVisualizer());
    if (Visualizer == none || Visualizer.m_kReachableTilesCache == none)
        return false;
    Visualizer.m_kReachableTilesCache.UpdateTileCacheIfNeeded();
    Visualizer.m_kReachableTilesCache.GetAllPathableTiles(Tiles, Visualizer.GetMobility());
    if (Tiles.Length == 0)
    {
        Reason = "native_reachable_cache_empty";
        return false;
    }
    Closest = Visualizer.m_kReachableTilesCache.GetClosestReachableDestination(GoalTile);
    // The resolver already solved the exact route to the verified socket.
    // A public marker leaves that path empty. Rebuild any proposed blue
    // from the current reachable cache; the rest is advisory geometry.
    bVerifiedAStar = HasVerifiedX4AStarGeometry(NativePlantStatus, GoalAStarPath.Length,
        GoalAStarPath.Length > 0 && GoalAStarPath[0] == Soldier.TileLocation,
        GoalAStarPath.Length > 0
            && GoalAStarPath[GoalAStarPath.Length - 1] == GoalTile);
    if (bVerifiedAStar)
        RouteSamples = Min(24, GoalAStarPath.Length - 1);
    Count = Min(48, Tiles.Length + RouteSamples + 1);
    UniformCount = Count - RouteSamples - 1;
    ContactDetectorsBefore = RemainingContactDetectors;
    TempoCoverBefore = RemainingTempoCoverChecks;
    DetectorsPerTile = ContactUnits.Length + ContactInteractives.Length;
    CurrentDistance = TileDistance(Soldier.TileLocation, GoalTile);
    GetVisibleThreats(Soldier, KnownEnemies);
    GetMeleeThreatReaches(Soldier, KnownEnemies, Reaches);
    GetThreatWeights(Soldier, KnownEnemies, Weights);
    CurrentRisk = ExposureRisk(Soldier, Soldier.TileLocation,
        KnownEnemies, Reaches, Weights);
    StartSupport = NearestSupportDistance(Soldier, Soldier.TileLocation);
    Reason = "no_safe_progress_endpoint";

    for (Sample = 0; Sample < Count; ++Sample)
    {
        RouteIndex = SabotageAStarSampleIndex(Sample, RouteSamples);
        if (RouteIndex > 0)
            Tile = GoalAStarPath[RouteIndex];
        else if (Sample == RouteSamples)
            Tile = Closest;
        else
        {
            UniformSample = Sample - RouteSamples - 1;
            Index = (UniformSample * Max(0, Tiles.Length - 1))
                / Max(1, UniformCount - 1);
            Tile = Tiles[Index];
        }
        if (Tile == Soldier.TileLocation
            || class'APX_PlantInteractionKnowledge'.static.ContainsTile(CheckedEndpoints, Tile))
            continue;
        CheckedEndpoints.AddItem(Tile);
        if (class'APX_PlantInteractionKnowledge'.static.ContainsTile(VisitedEndpoints, Tile))
        {
            ++SkippedVisited;
            continue;
        }
        Progress = CurrentDistance - TileDistance(Tile, GoalTile);
        if (RouteIndex == 0 && Progress < 1.0)
        {
            ++SkippedNoProgress;
            continue;
        }
        if (!BuildSabotageRecoveryPath(Soldier, Visualizer, Tile, CurrentRisk, StartSupport,
                KnownEnemies, Reaches, Weights, CandidatePath, EndRisk, NativeRejections))
        {
            ++RejectedNativePath;
            ++Rejected;
            continue;
        }
        if (!HasSabotageContactScanBudget(CandidatePath.Length - 1, DetectorsPerTile,
                RemainingContactDetectors, RemainingContactTiles, RemainingContactLOS)
            || RemainingTempoCoverChecks < CandidatePath.Length - 1)
        {
            ++RejectedBudget;
            ++Rejected;
            continue;
        }
        if (class'APX_ConcealmentPlanner'.static.InspectPathRisk(
            Soldier, CandidatePath, ConcealmentReason,
            RemainingConcealmentChecks))
        {
            ++RejectedConcealment;
            ++Rejected;
            continue;
        }
        if (!BlueRouteExplosiveSafe(Soldier, CandidatePath, KnownEnemies,
            RemainingTempoCoverChecks, ExplosionSnapshot))
        {
            ++RejectedExplosive;
            ++Rejected;
            continue;
        }
        ContactStatus = class'APX_ContactEnvelope'.static.AssessRoute(
            Soldier, CandidatePath, ContactUnits, ContactInteractives,
            bSnapshotComplete, SnapshotReason, 0, RemainingContactDetectors,
            RemainingContactTiles, RemainingContactLOS, ContactReason);
        if (ContactStatus != 0)
        {
            ++RejectedContact;
            ++Rejected;
            continue; // Unknown and Caution never become Clear.
        }
        // Reuse the existing explosion budget for endpoint too.
        if (class'APX_ExplosiveCoverKnowledge'.static.InspectRiskAtTile(
            Soldier, Tile, KnownEnemies, RemainingCoverChecks, ExplosionSnapshot) > 0.0)
        {
            ++RejectedExplosive;
            ++Rejected;
            continue;
        }
        ++Cleared;
        FormationLoss = FMax(0.0,
            SquadPositionScore(Soldier, Soldier.TileLocation)
            - SquadPositionScore(Soldier, Tile));
        if (RouteIndex > 0)
        {
            ++AcceptedDetours;
            CandidateScore = ScoreSabotageAStarDetour(RouteIndex,
                CurrentRisk, EndRisk, FormationLoss, ContactStatus == 0, true);
        }
        else
            CandidateScore = ScoreSabotageRecovery(CurrentDistance,
                TileDistance(Tile, GoalTile), CurrentRisk, EndRisk,
                FormationLoss, ContactStatus == 0, true);
        if (CandidateScore > Score)
        {
            Path = CandidatePath;
            Score = CandidateScore;
            if (RouteIndex > 0)
                Reason = "safe_native_blue_on_verified_x4_astar_prefix";
            else
                Reason = "native_current_clear_objective_progress";
        }
    }
    if (Path.Length == 0 && RejectedBudget > 0)
        Reason = "no_clear_x4_path_within_inspection_budget";
    `log("SabotageCC objective recovery|unit=" $ Soldier.ObjectID
        $ "|goal_x=" $ GoalTile.X $ "|goal_y=" $ GoalTile.Y
        $ "|goal_z=" $ GoalTile.Z
        $ "|native_plant_status=" $ NativePlantStatus
        $ "|native_plant_reason=" $ NativePlantReason
        $ "|sample_slots=" $ Count
        $ "|native_samples=" $ CheckedEndpoints.Length
        $ "|astar_solved=" $ (GoalAStarPath.Length > 1)
        $ "|astar_verified=" $ bVerifiedAStar
        $ "|astar_length=" $ GoalAStarPath.Length
        $ "|astar_prefix_samples=" $ RouteSamples
        $ "|skipped_no_progress=" $ SkippedNoProgress
        $ "|skipped_visited=" $ SkippedVisited
        $ "|rejected_budget=" $ RejectedBudget
        $ "|contact_detectors_before=" $ ContactDetectorsBefore
        $ "|contact_detectors_left=" $ RemainingContactDetectors
        $ "|tempo_cover_before=" $ TempoCoverBefore
        $ "|tempo_cover_left=" $ RemainingTempoCoverChecks
        $ "|rejected_native_path=" $ RejectedNativePath
        $ SabotagePathRejectionFields(NativeRejections)
        $ "|rejected_concealment=" $ RejectedConcealment
        $ "|rejected_explosive=" $ RejectedExplosive
        $ "|rejected_contact=" $ RejectedContact
        $ "|native_detours_checked=" $ AcceptedDetours
        $ "|clear_routes=" $ Cleared $ "|rejected_routes=" $ Rejected
        $ "|chosen=" $ (Path.Length > 1) $ "|reason=" $ Reason,
        true, 'AutoplayXCom2');
    return Path.Length > 1;
}

static function bool HasLegalMove(XComGameState_Unit UnitState)
{
    local GameRulesCache_Unit UnitCache;
    local StateObjectReference MoveRef;
    local int Index;

    MoveRef = UnitState.FindAbility('StandardMove');
    if (MoveRef.ObjectID == 0
        || !`TACTICALRULES.GetGameRulesCache_Unit(UnitState.GetReference(), UnitCache))
        return false;
    for (Index = 0; Index < UnitCache.AvailableActions.Length; ++Index)
    {
        if (UnitCache.AvailableActions[Index].AbilityObjectRef.ObjectID == MoveRef.ObjectID
            && UnitCache.AvailableActions[Index].bInputTriggered
            && UnitCache.AvailableActions[Index].AvailableCode == 'AA_Success')
            return true;
    }
    return false;
}

/** Value a blue approach in tile units. Reaching the marked ring this turn
 * has more value than speculative progress. A remaining AP retains flexibility.
 */
static function float ScoreCivilianApproach(int Margin, float Progress, bool bReachesRing,
    float Cost, float ExtraRisk, int RetainedAP)
{
    local float Urgency;

    if (Margin < 0 || Progress <= 0.0 || (!bReachesRing && Progress < 1.0)
        || Cost <= 0.0 || ExtraRisk > 8.0)
        return -10000.0;
    Urgency = FMax(6.0, 30.0 - Margin * 7.0);
    if (bReachesRing)
        return 73.0 + Urgency - Cost * 0.5 - ExtraRisk * 1.5 + Min(1, RetainedAP) * 4.0;
    return 17.0 + Urgency + FMin(18.0, Progress * 3.0) - Cost * 0.5 - ExtraRisk * 1.5
        + Min(1, RetainedAP) * 4.0;
}

/** Select a current visible rescue marker with the shortest geometric approach.
 * The caller excludes already probed IDs. Reachability is tested separately.
 */
private static function XComGameState_Unit NearestRescueCivilian(TTile Origin,
    const out array<StateObjectReference> Civilians, const out array<int> Probed)
{
    local XComGameState_Unit Civilian, Nearest;
    local StateObjectReference CivilianRef;
    local float Distance, BestDistance;

    BestDistance = 1000000.0;
    foreach Civilians(CivilianRef)
    {
        if (Probed.Find(CivilianRef.ObjectID) != INDEX_NONE)
            continue;
        Civilian = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(CivilianRef.ObjectID));
        if (!class'APX_CivilianRescueKnowledge'.static.IsVisibleRescueCivilian(Civilian))
            continue;
        Distance = TileDistance(Origin, Civilian.TileLocation);
        if (Distance < BestDistance)
        {
            BestDistance = Distance;
            Nearest = Civilian;
        }
    }
    return Nearest;
}

/** Reject a proposed route if any step exceeds the blue cost, loses
 * squad support or lacks verified clearance from delayed effects.
 */
private static function bool CheckSupportedBlueSteps(XComGameState_Unit Soldier,
    X2ReachableTilesCache Cache, const out array<TTile> Path, float MaxCost,
    float StartSupport, APX_HazardKnowledge Hazards, out string Reason)
{
    local int Step;

    Reason = "path_cost";
    if (Hazards == none || Path.Length > 64 || ReadDetonationPathAP(Cache, Path, MaxCost, 1) != 1)
        return false;
    for (Step = 1; Step < Path.Length; ++Step)
    {
        Reason = "support";
        if (!IsSupportedAdvanceStep(StartSupport, NearestSupportDistance(Soldier, Path[Step])))
            return false;
        Reason = "delayed_risk_or_unknown";
        if (!IsSweepLocalDelayedSafe(Hazards, Path[Step]))
            return false;
    }
    return true;
}

/** Check a single route under the remaining safety budgets. Only the
 * geometry and risk are shared across goals. The caller prices each
 * marker independently, even when both lead to the same legal tile.
 */
private static function bool CheckCivilianRoute(XComGameState_Unit Soldier, XGUnit Visualizer,
    TTile Tile, float StartSupport, int Margin, out CivilianPathMemo Memo, out int RemainingConcealment,
    out int RemainingCover, out array<TTile> Path, out float ExtraRisk, out string Reason,
    APX_ExplosiveCoverKnowledge ExplosionSnapshot, APX_HazardKnowledge Hazards, float MaxCost)
{
    if (Margin == 0)
    {
        if (class'APX_PlantInteractionKnowledge'.static.ContainsTile(Memo.Checked, Tile))
        {
            Reason = "previously_rejected";
            if (Memo.SafePath.Length < 2 || Memo.SafePath[Memo.SafePath.Length - 1] != Tile)
                return false;
            Path = Memo.SafePath;
            ExtraRisk = Memo.ExtraRisk;
            return true;
        }
        Memo.Checked.AddItem(Tile);
    }
    Reason = "native_path";
    if (!Visualizer.m_kReachableTilesCache.BuildPathToTile(Tile, Path) || Path.Length < 2
        || Path[0] != Soldier.TileLocation || Path[Path.Length - 1] != Tile)
        return false;
    if (Hazards != none && !CheckSupportedBlueSteps(Soldier, Visualizer.m_kReachableTilesCache,
        Path, MaxCost, StartSupport, Hazards, Reason))
        return false;
    if (!CheckTimedObjectPath(Soldier, Path, ExtraRisk, RemainingConcealment, RemainingCover,
        ExplosionSnapshot, Reason))
        return false;

    if (Margin == 0)
    {
        Memo.SafePath = Path;
        Memo.ExtraRisk = ExtraRisk;
    }
    return true;
}

/** Build one affordable blue path to an actual cache endpoint. All offers
 * use the same exposure, cover, concealment and rescue score. The extra
 * attempt supplies the current delayed snapshot and blue cache limit.
 */
private static function bool ScoreCivilianPath(XComGameState_Unit Soldier, XGUnit Visualizer,
    XComGameState_Unit Civilian, TTile Tile, int Margin, int RetainedAP, float StartSupport,
    out int RemainingConcealment, out int RemainingCover, out array<TTile> Path, out float Score,
    out string Reason, out CivilianPathMemo Memo, optional APX_ExplosiveCoverKnowledge ExplosionSnapshot,
    optional APX_HazardKnowledge Hazards, optional float MaxCost, optional APX_CivilianDelay CivilianDelay)
{
    local TTile Origin;
    local float Before, After, Radius, Cost, ExtraRisk;
    local bool bInRing;

    Path.Length = 0;
    Score = -10000.0;
    Origin = Soldier.TileLocation;
    Reason = "endpoint";
    if (Tile == Origin || Tile == Civilian.TileLocation || !IsKnownCombatTile(Tile)
        || !Visualizer.m_kReachableTilesCache.IsTileReachable(Tile)
        || !IsSupportedAdvanceDestination(StartSupport, NearestSupportDistance(Soldier, Tile)))
        return false;
    Reason = "cost";
    Cost = Visualizer.m_kReachableTilesCache.GetPathCostToTile(Tile);
    if (Cost <= 0.0 || Cost > Visualizer.GetMobility())
        return false;

    // The rescue radius and the SDK tile width are both floats.
    Radius = Civilian.RescueRingRadius / class'XComWorldData'.const.WORLD_StepSize;
    Before = TileDistance(Origin, Civilian.TileLocation);
    After = TileDistance(Tile, Civilian.TileLocation);
    bInRing = Tile.Z == Civilian.TileLocation.Z && After <= Radius;
    Reason = "no_progress";
    if (Before <= After || (!bInRing && Before - After < 1.0)
        || (Origin.Z == Civilian.TileLocation.Z && Before <= Radius))
        return false;
    if (!CheckCivilianRoute(Soldier, Visualizer, Tile, StartSupport, Margin, Memo,
        RemainingConcealment, RemainingCover, Path, ExtraRisk, Reason, ExplosionSnapshot, Hazards, MaxCost))
        return false;

    Score = ScoreCivilianApproach(Margin, Before - After, bInRing, Cost, ExtraRisk, RetainedAP);
    if (CivilianDelay != none && Score > 0.0)
        Score = CivilianDelay.PriceRoute(Soldier, Civilian, bInRing, Before, After, Score, Path);
    Reason = "progress";
    if (bInRing)
        Reason = "ring";
    return Score > 0.0;
}

/** Return at most one candidate for this soldier. Try at most two nearby
 * recognized civilians and a short prefix for a rejected direct approach.
 * Record the attempted endpoints so the late pass cannot repeat them.
 * Kind distinguishes projected progress from entry into a rescue ring.
 */
static function bool ChooseCivilianMove(XComGameState_Unit Soldier,
    const out array<StateObjectReference> Civilians, int Margin, int HistoryIndex,
    out int RemainingProbes, out int RemainingConcealment, out int RemainingCover,
    out array<TTile> Result, out float Score, out int CivilianID, out string Kind, out array<TTile> Tried,
    optional APX_ExplosiveCoverKnowledge ExplosionSnapshot, optional APX_CivilianDelay CivilianDelay)
{
    local XGUnit Visualizer;
    local XComGameState_Unit Civilian;
    local array<int> Probed;
    local array<name> RemainingPoints;
    local array<TTile> Path;
    local float CandidateScore, StartSupport;
    local int Probe, Branch;
    local CivilianPathMemo Memo;
    local TTile Goal, Tile;
    local string Reason;

    Tried.Length = 0;
    Kind = "none";
    Result.Length = 0;
    Score = -10000.0;
    CivilianID = 0;
    if (Margin < 0 || Civilians.Length == 0 || RemainingProbes <= 0 || RemainingCover <= 0
        || Soldier == none || !Soldier.IsAbleToAct() || !HasLegalMove(Soldier)
        || `XCOMHISTORY.GetCurrentHistoryIndex() != HistoryIndex
        || !ActionPointsAfterBlueMove(Soldier, RemainingPoints))
        return false;
    Visualizer = XGUnit(Soldier.GetVisualizer());
    if (Visualizer == none || Visualizer.m_kReachableTilesCache == none)
        return false;
    Visualizer.m_kReachableTilesCache.UpdateTileCacheIfNeeded();
    StartSupport = NearestSupportDistance(Soldier, Soldier.TileLocation);

    for (Probe = 0; Probe < 2 && RemainingProbes > 0 && RemainingCover > 0; ++Probe)
    {
        Civilian = NearestRescueCivilian(Soldier.TileLocation, Civilians, Probed);
        if (Civilian == none)
            break;
        Probed.AddItem(Civilian.ObjectID);
        for (Branch = 0; Branch < 2 && RemainingProbes > 0 && RemainingCover > 0; ++Branch)
        {
            --RemainingProbes;
            Goal = Civilian.TileLocation;
            if (Branch > 0)
            {
                Goal.X = (Soldier.TileLocation.X + Goal.X) / 2;
                Goal.Y = (Soldier.TileLocation.Y + Goal.Y) / 2;
                Goal.Z = Soldier.TileLocation.Z;
            }
            Tile = Visualizer.m_kReachableTilesCache.GetClosestReachableDestination(Goal);
            // A midpoint query can resolve to the failed direct endpoint.
            if (Margin <= 1 && Branch > 0 && Tried.Length > 0 && Tried[Tried.Length - 1] == Tile)
                continue;
            Tried.AddItem(Tile);
            if (!ScoreCivilianPath(Soldier, Visualizer, Civilian, Tile, Margin,
                RemainingPoints.Length, StartSupport, RemainingConcealment, RemainingCover,
                Path, CandidateScore, Reason, Memo, ExplosionSnapshot, none, 0.0, CivilianDelay))
                continue;
            if (CandidateScore > Score)
            {
                Result = Path;
                Score = CandidateScore;
                CivilianID = Civilian.ObjectID;
                Kind = Reason;
            }
            break;
        }
    }
    return CivilianID > 0 && `XCOMHISTORY.GetCurrentHistoryIndex() == HistoryIndex;
}

/** Rank up to 24 coordinates from one native blue list for each of the
 * two nearest visible markers. Geometry only chooses the one new endpoint
 * to check. It cannot certify cost, safety or a successful rescue.
 */
private static function XComGameState_Unit CivilianAlternateTile(TTile Origin,
    const out array<StateObjectReference> Civilians, const out array<TTile> Tiles,
    const out array<TTile> Tried, int Margin, int RetainedAP, out TTile Destination)
{
    local array<int> Probed;
    local XComGameState_Unit Civilian, BestCivilian;
    local int Probe, Sample, Count, Index;
    local TTile Tile;
    local float Radius, Before, After, Estimate, BestEstimate;
    local bool bInRing;

    Count = Min(24, Tiles.Length);
    for (Probe = 0; Probe < 2; ++Probe)
    {
        Civilian = NearestRescueCivilian(Origin, Civilians, Probed);
        if (Civilian == none)
            break;
        Probed.AddItem(Civilian.ObjectID);
        Radius = Civilian.RescueRingRadius / class'XComWorldData'.const.WORLD_StepSize;
        Before = TileDistance(Origin, Civilian.TileLocation);
        if (Origin.Z == Civilian.TileLocation.Z && Before <= Radius)
            continue;
        for (Sample = 0; Sample < Count; ++Sample)
        {
            Index = (Sample * (Tiles.Length - 1)) / Max(1, Count - 1);
            Tile = Tiles[Index];
            if (Tile == Origin || Tile == Civilian.TileLocation
                || class'APX_PlantInteractionKnowledge'.static.ContainsTile(Tried, Tile))
                continue;
            After = TileDistance(Tile, Civilian.TileLocation);
            bInRing = Tile.Z == Civilian.TileLocation.Z && After <= Radius;
            Estimate = ScoreCivilianApproach(Margin, Before - After, bInRing,
                TileDistance(Origin, Tile), 0.0, RetainedAP);
            if (Estimate > BestEstimate)
            {
                BestEstimate = Estimate;
                BestCivilian = Civilian;
                Destination = Tile;
            }
        }
    }
    return BestCivilian;
}

/** Spend one unused squad probe on a different blue endpoint for this
 * soldier. Even an empty native list consumes the probe. Return only a
 * legal proposal from the current frame. The controller checks identity.
 */
static function bool ChooseCivilianAlternative(XComGameState_Unit Soldier,
    const out array<StateObjectReference> Civilians, const out array<TTile> Tried,
    int Margin, int HistoryIndex, out int RemainingProbes, out int RemainingConcealment,
    out int RemainingCover, out array<TTile> Path, out float Score, out int CivilianID,
    out string Reason, APX_HazardKnowledge Hazards, APX_ExplosiveCoverKnowledge ExplosionSnapshot,
    APX_CivilianDelay CivilianDelay)
{
    local XGUnit Visualizer;
    local X2ReachableTilesCache Cache;
    local XComGameState_Unit Civilian;
    local array<name> RemainingPoints;
    local array<TTile> Tiles;
    local TTile Origin, Destination;
    local CivilianPathMemo Memo;
    local float MaxCost;

    Path.Length = 0;
    Score = -10000.0;
    CivilianID = 0;
    Reason = "not_eligible";
    if (Margin < 0 || Margin > 1 || Tried.Length == 0 || Civilians.Length == 0
        || Soldier == none || Hazards == none || !Soldier.IsAbleToAct() || !HasLegalMove(Soldier)
        || `XCOMHISTORY.GetCurrentHistoryIndex() != HistoryIndex)
        return false;
    Reason = "budget";
    if (RemainingProbes <= 0 || RemainingCover <= 0)
        return false;
    if (Soldier.IsConcealed() && RemainingConcealment <= 0)
    {
        if (Margin == 0)
            Reason = "concealment_budget";
        return false;
    }
    Reason = "move_cost";
    if (!ActionPointsAfterBlueMove(Soldier, RemainingPoints))
        return false;
    Reason = "cache";
    Visualizer = XGUnit(Soldier.GetVisualizer());
    if (Visualizer == none || Visualizer.m_kReachableTilesCache == none)
        return false;
    Cache = Visualizer.m_kReachableTilesCache;
    Cache.UpdateTileCacheIfNeeded();
    Cache.GetCacheOriginAndMaxCost(Origin, MaxCost);
    MaxCost = FMin(MaxCost, Visualizer.GetMobility());
    if (Origin != Soldier.TileLocation || MaxCost <= 0.0)
        return false;
    --RemainingProbes;
    Cache.GetAllPathableTiles(Tiles, MaxCost);
    Reason = "no_new_endpoint";
    Civilian = CivilianAlternateTile(Origin, Civilians, Tiles, Tried, Margin, RemainingPoints.Length, Destination);
    if (Civilian == none)
        return false;
    CivilianID = Civilian.ObjectID;
    if (!ScoreCivilianPath(Soldier, Visualizer, Civilian, Destination, Margin, RemainingPoints.Length,
        NearestSupportDistance(Soldier, Origin), RemainingConcealment, RemainingCover,
        Path, Score, Reason, Memo, ExplosionSnapshot, Hazards, MaxCost, CivilianDelay))
        return false;
    if (`XCOMHISTORY.GetCurrentHistoryIndex() != HistoryIndex || !Soldier.IsAbleToAct()
        || !HasLegalMove(Soldier) || !class'APX_CivilianRescueKnowledge'.static.IsVisibleRescueCivilian(Civilian))
    {
        Reason = "changed";
        return false;
    }
    return true;
}

/** Nominal HP from the installed stock self-heal effect (not a future cast).
 * Match the SDK's tech and gremlin modifiers, cap by missing health, and
 * decline an unfamiliar effect shape rather than guessing a heal amount.
 */
static function float CivilianSelfHealHP(XComGameState_Unit Soldier, XComGameState_Ability Ability)
{
    local X2AbilityTemplate Template;
    local X2Effect Effect;
    local X2Effect_ApplyMedikitHeal Heal;
    local XComGameState_HeadquartersXCom HQ;
    local XComGameState_Item Item;
    local X2GremlinTemplate Gremlin;
    local int Amount, Matches;

    if (Soldier == none || Ability == none || Ability.OwnerStateObject.ObjectID != Soldier.ObjectID)
        return 0.0;
    Template = Ability.GetMyTemplate();
    if (Template == none || Template.AbilityTargetEffects.Length > 16
        || Template.AbilityToHitCalc == none
        || Template.AbilityToHitCalc.Class != class'X2AbilityToHitCalc_DeadEye')
        return 0.0;
    foreach Template.AbilityTargetEffects(Effect)
    {
        Heal = X2Effect_ApplyMedikitHeal(Effect);
        if (Heal == none)
            continue;
        if (++Matches != 1 || Heal.Class != class'X2Effect_ApplyMedikitHeal'
            || !Heal.bApplyOnHit || Heal.TargetConditions.Length > 0
            || Heal.ApplyChanceFn != none || Heal.ApplyChance != 0)
            return 0.0;
        Amount = Heal.PerUseHP;
        if (Heal.IncreasedHealProject != '')
        {
            HQ = XComGameState_HeadquartersXCom(`XCOMHISTORY.GetSingleGameStateObjectForClass(
                class'XComGameState_HeadquartersXCom', true));
            if (HQ != none && HQ.IsTechResearched(Heal.IncreasedHealProject))
                Amount = Heal.IncreasedPerUseHP;
        }
        Item = Ability.GetSourceWeapon();
        if (Item != none)
        {
            Gremlin = X2GremlinTemplate(Item.GetMyTemplate());
            if (Gremlin != none)
                Amount += Gremlin.HealingBonus;
        }
    }
    return FClamp(float(Amount), 0.0, FMax(0.0, Soldier.GetMaxStat(eStat_HP) - Soldier.GetCurrentStat(eStat_HP)));
}

/** Maximum nominal noncritical HP/shield damage from one configured weapon
 * hit. No hit roll, ammo, cooldown, private intention or special-attack claim.
 * Armour uses the same one-hit approximation as the legal attack ranking.
 */
static function float CivilianNominalHit(int Damage, int Spread, int PlusOne, int Pierce, float Armor)
{
    local float Maximum;

    if (Damage <= 0 || Spread < 0 || PlusOne < 0 || PlusOne > 100 || Pierce < 0)
        return -1.0;
    Maximum = float(Damage + Spread);
    if (PlusOne > 0)
        Maximum += 1.0;
    return FMax(1.0, Maximum - FMax(0.0, Armor - float(Pierce)));
}

/** Check a nominal current-position direct weapon envelope. Melee may use
 * the existing fresh-turn reach estimate, not a verified path. For a ranged
 * weapon, use current sight radius, explicit tile range if set and tile LOS.
 * 0 means no observed direct hit opportunity, -1 unsupported metadata.
 * A zero is NOT proof against movement, AoE, abilities or unseen hostiles.
 */
static function float CivilianThreatHit(XComGameState_Unit Enemy, X2WeaponTemplate Weapon,
    XComGameState_Unit Subject, TTile Tile, float MeleeReach)
{
    local float Range, Distance;
    local TTile EnemyTile;
    local GameRulesCache_VisibilityInfo Visibility;

    if (Enemy == none || Subject == none || Weapon == none || `XWORLD == none)
        return -1.0;
    EnemyTile = Enemy.TileLocation;
    Distance = VSize(`XWORLD.GetPositionFromTileCoordinates(EnemyTile)
        - `XWORLD.GetPositionFromTileCoordinates(Tile));
    if (Enemy.IsMeleeOnly())
    {
        if (MeleeReach < 0.0)
            return -1.0;
        if (TileDistance(EnemyTile, Tile) > MeleeReach)
            return 0.0;
    }
    else
    {
        Range = Enemy.GetCurrentStat(eStat_SightRadius)
            * class'XComWorldData'.const.WORLD_METERS_TO_UNITS_MULTIPLIER;
        if (Range <= 0.0 || Weapon.iRange < -1 || Weapon.iRange == 0)
            return -1.0;
        if (Weapon.iRange > 0)
            Range = FMin(Range, float(Weapon.iRange) * class'XComWorldData'.const.WORLD_StepSize);
        if (Distance > Range || !`XWORLD.CanSeeTileToTile(EnemyTile, Tile, Visibility))
            return 0.0;
    }
    return CivilianNominalHit(Weapon.BaseDamage.Damage, Weapon.BaseDamage.Spread,
        Weapon.BaseDamage.PlusOne, Weapon.BaseDamage.Pierce, Subject.GetArmorMitigationForUnitFlag());
}

/** Estimate the fraction of a nominal rifle hit that defense can remove.
 * Directional cover and overcap aim affect both sides of the comparison.
 * This ranks plausible lethal lanes, without simulating an enemy order.
 */
private static function float AidPreventedHit(XComGameState_Unit Soldier, XComGameState_Unit Enemy,
    X2WeaponTemplate Weapon, TTile Tile, int Defense)
{
    local ECoverType Cover;
    local vector FromPoint, ToPoint;
    local float Aim, Angle, Present, ProtectedAim;

    Aim = Enemy.GetCurrentStat(eStat_Offense) + Weapon.Aim - Soldier.GetCurrentStat(eStat_Defense);
    if (Soldier.GetMyTemplate() != none && Soldier.GetMyTemplate().bCanTakeCover)
    {
        FromPoint = `XWORLD.GetPositionFromTileCoordinates(Enemy.TileLocation);
        ToPoint = `XWORLD.GetPositionFromTileCoordinates(Tile);
        Cover = `XWORLD.GetCoverTypeForTarget(FromPoint, ToPoint, Angle);
        if (Cover == CT_Standing)
            Aim -= class'X2AbilityToHitCalc_StandardAim'.default.HIGH_COVER_BONUS;
        else if (Cover == CT_MidLevel)
            Aim -= class'X2AbilityToHitCalc_StandardAim'.default.LOW_COVER_BONUS;
    }
    Present = FClamp(Aim, 0.0, 100.0);
    ProtectedAim = FClamp(Aim - float(Defense), 0.0, 100.0);
    return FClamp((Present - ProtectedAim) / 20.0, 0.0, 1.0) * (0.5 + Present / 200.0);
}

/** The installed hit-dependent pull can miss without consuming the
 * entire turn. A loaded gun with a lethal lane may still fire afterwards.
 * Check the current template instead of assuming this for all pullers.
 */
private static function bool CanFireAfterPullMiss(XComGameState_Unit Enemy)
{
    local StateObjectReference Ref;
    local XComGameState_Ability Pull;
    local X2AbilityTemplate Template;
    local X2AbilityCost_ActionPoints Cost;

    Ref = Enemy.FindAbility(class'X2Ability_Viper'.default.GetOverHereAbilityName);
    if (Ref.ObjectID <= 0 || `XCOMHISTORY == none)
        return false;
    Pull = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
    if (Pull == none || Pull.bRemoved || Pull.ObjectID != Ref.ObjectID
        || Pull.OwnerStateObject.ObjectID != Enemy.ObjectID
        || Pull.GetMyTemplateName() != class'X2Ability_Viper'.default.GetOverHereAbilityName)
        return false;
    Template = Pull.GetMyTemplate();
    if (Template == none || Template.AbilityCosts.Length != 1
        || !class'APX_AidExposure'.static.HitDependentPull(Template))
        return false;
    Cost = X2AbilityCost_ActionPoints(Template.AbilityCosts[0]);
    return Cost != none && Cost.Class == class'X2AbilityCost_ActionPoints'
        && Cost.iNumPoints == 1 && !Cost.bConsumeAllPoints;
}

/**
 * Small Aid tie-breaker for a potentially lethal ranged hit in a current
 * firing lane. Crit is an upper bound. Never price a psi or grenade effect
 * as a preventable rifle hit. Unsupported damage data earns no premium.
 */
static function float AidGunValue(XComGameState_Unit Soldier, XComGameState_Unit Enemy, TTile Tile, int Defense)
{
    local XComGameState_Item Item;
    local X2WeaponTemplate Weapon;
    local float Hit, Health, Weight;

    if (Defense <= 0 || Enemy.IsMeleeOnly() || !Enemy.IsAbleToAct())
        return 0.0;
    Item = Enemy.GetPrimaryWeapon();
    if (Item == none || Item.Ammo <= 0)
        return 0.0;
    Weapon = X2WeaponTemplate(Item.GetMyTemplate());
    if (Weapon == none || Weapon.BaseDamage.DamageType == ''
        || Soldier.IsImmuneToDamage(Weapon.BaseDamage.DamageType))
        return 0.0;
    Hit = CivilianThreatHit(Enemy, Weapon, Soldier, Tile, -1.0);
    Health = Soldier.GetCurrentStat(eStat_HP) + Soldier.GetCurrentStat(eStat_ShieldHP);
    if (Hit <= 0.0 || Health <= 0.0)
        return 0.0;
    Weight = AidPreventedHit(Soldier, Enemy, Weapon, Tile, Defense);
    // A spent ally cannot walk out of this firing lane. This is a bounded
    // priority, not a second hit or knowledge of the enemy's future roll.
    if (Weight > 0.0 && Soldier.NumActionPoints() == 0 && CanFireAfterPullMiss(Enemy))
        Weight *= 1.5;
    if (Hit >= Health)
        return 10.0 * Weight;
    if (Hit + Weapon.BaseDamage.Crit >= Health)
        return 6.0 * Weight;
    return 0.0;
}

/** Read a bounded same-frame comparison of known, immediate hostile weapons.
 * Sum one nominal hit per visible enemy at origin and legal rescue endpoint;
 * at the actual visible marker count possible lethal direct hits separately.
 * The sum is a stress case, not expected damage or a prediction of targeting.
 * Reuse existing melee reach; never inspect hostile readiness or invoke a cast.
 * Missing metadata or exhausted shared checks leaves the old ranking intact.
 */
static function bool ReadCivilianMedicalRisk(XComGameState_Unit Soldier, XComGameState_Unit Civilian,
    TTile Destination, int HistoryIndex, int AttackTargetID, out int RemainingChecks,
    out array<StateObjectReference> Enemies, out float StartDamage, out float EndDamage,
    out float RemovedStartDamage, out int CivilianThreats, out int RemovedCivilianThreats)
{
    local StateObjectReference Ref;
    local XComGameState_Unit Enemy;
    local XComGameState_Item Item;
    local X2WeaponTemplate Weapon;
    local float StartHit, EndHit, CivilianHit, MeleeReach, CivilianHealth;

    StartDamage = 0.0;
    EndDamage = 0.0;
    RemovedStartDamage = 0.0;
    CivilianThreats = 0;
    RemovedCivilianThreats = 0;
    Enemies.Length = 0;
    if (Soldier == none || Civilian == none || `XCOMHISTORY == none || `XWORLD == none
        || `XCOMHISTORY.GetCurrentHistoryIndex() != HistoryIndex
        || !class'APX_CivilianRescueKnowledge'.static.IsVisibleRescueCivilian(Civilian))
        return false;
    GetImmediateThreats(Soldier, Enemies);
    if (Enemies.Length == 0 || Enemies.Length > 16 || RemainingChecks < Enemies.Length * 3)
        return false;
    CivilianHealth = Civilian.GetCurrentStat(eStat_HP) + Civilian.GetCurrentStat(eStat_ShieldHP);
    if (CivilianHealth <= 0.0)
        return false;
    foreach Enemies(Ref)
    {
        RemainingChecks -= 3;
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
        if (Enemy == none || class'APX_CombatPlanner'.static.IsReclaimableControlledSquadmate(Soldier, Enemy))
            return false;
        Item = Enemy.GetPrimaryWeapon();
        if (Item == none)
            return false;
        Weapon = X2WeaponTemplate(Item.GetMyTemplate());
        MeleeReach = -1.0;
        if (Enemy.IsMeleeOnly())
            MeleeReach = GetMeleeThreatReach(Enemy);
        StartHit = CivilianThreatHit(Enemy, Weapon, Soldier, Soldier.TileLocation, MeleeReach);
        EndHit = CivilianThreatHit(Enemy, Weapon, Soldier, Destination, MeleeReach);
        CivilianHit = CivilianThreatHit(Enemy, Weapon, Civilian, Civilian.TileLocation, MeleeReach);
        if (StartHit < 0.0 || EndHit < 0.0 || CivilianHit < 0.0)
            return false;
        StartDamage += StartHit;
        EndDamage += EndHit;
        if (CivilianHit >= CivilianHealth)
        {
            ++CivilianThreats;
            if (Enemy.ObjectID == AttackTargetID)
                ++RemovedCivilianThreats;
        }
        if (Enemy.ObjectID == AttackTargetID)
            RemovedStartDamage = StartHit;
    }
    return `XCOMHISTORY.GetCurrentHistoryIndex() == HistoryIndex;
}

/** 0 keep normal rescue competition, 1 prefer self-heal, 2 keep the already
 * legal threatening-enemy attack. HP includes current shield, heal is HP only.
 * Securing one civilian transfers available -> rescued, not extra margin.
 * Keep ordinary rescue ranking if its endpoint survives the modeled hits.
 * A kill estimate only competes when the endpoint also faces lethal stress.
 * At exact quota, do not defer an in-ring rescue of a directly threatened
 * civilian if healing spends the last blue opportunity; a remaining heal
 * after blue also favors rescuing first when exposure does not increase.
 * Otherwise require a lethal nominal stress case at the endpoint and a
 * nonlethal/improved margin after healing. Neither option is guaranteed safe.
 */
static function int CivilianMedicalPreference(int Margin, bool bReachesRing, int CivilianThreats,
    float Health, float HealHP, float StartDamage, float EndDamage,
    bool bHealRetainsBlue, bool bMoveRetainsHeal, float KillChance,
    float RemovedStartDamage, int RemovedCivilianThreats)
{
    local bool bCriticalRescue;

    if (Margin < 0 || Health <= 0.0 || HealHP <= 0.0 || StartDamage < 0.0 || EndDamage < Health)
        return 0;
    bCriticalRescue = Margin == 0 && bReachesRing && CivilianThreats > 0;
    if (KillChance >= 0.85 && RemovedStartDamage > 0.0 && StartDamage >= Health
        && StartDamage - RemovedStartDamage < Health
        && (!bCriticalRescue || RemovedCivilianThreats == CivilianThreats))
        return 2;
    if (StartDamage >= Health + HealHP || StartDamage - EndDamage >= HealHP)
        return 0;
    if (bCriticalRescue && (!bHealRetainsBlue || (bMoveRetainsHeal && EndDamage <= StartDamage)))
        return 0;
    return 1;
}

/** Win only the local rescue comparison, without exceeding ordinary rescue
 * priority or reducing an already higher native medical score. */
static function float CivilianMedicalCompetitionScore(float NativeHeal, float RescueScore)
{
    return FMax(NativeHeal, FMin(107.0, RescueScore + 0.25));
}

/**
 * Conservative one-AP mission progress when the actual SabotageTransmitter
 * timer would otherwise cede the entire turn to obsolete contact search.
 * Only meaningful reduction in remaining goal distance has value; risk,
 * retained concealment and native legality remain separate hard gates.
 */
static function float ScoreTimedBerserkerLastAP(float Progress, int TimerTurns,
    float AdditionalExposure, bool bSafeConcealment)
{
    if (TimerTurns <= 0 || TimerTurns > 4 || Progress < 1.0 || !bSafeConcealment || AdditionalExposure > 8.0)
        return -10000.0;
    return 36.0 + FMin(12.0, Progress * 3.0)
        - FMax(0.0, AdditionalExposure) * 1.5;
}

/**
 * Check the complete native route with shared inspection budgets.
 * Return the first refusal and its arrival index when known. A zero index
 * means the whole route was rejected without identifying a specific edge.
 */
static function bool CheckTimedObjectPath(XComGameState_Unit Soldier,
    const out array<TTile> Path, out float ExtraRisk,
    out int RemainingConcealmentChecks, out int RemainingTempoCoverChecks,
    optional APX_ExplosiveCoverKnowledge ExplosionSnapshot,
    optional out string RejectReason, optional out int RejectStep,
    optional float AvoidedBlast)
{
    local array<StateObjectReference> KnownEnemies;
    local array<float> Reaches, Weights;
    local float OriginRisk, StepRisk;
    local string ConcealmentReason;
    local int Step;

    ExtraRisk = 0.0;
    RejectStep = 0;
    RejectReason = "";
    if (RemainingTempoCoverChecks < Path.Length - 1)
    {
        RejectReason = "cover_budget";
        return false;
    }
    if (class'APX_ConcealmentPlanner'.static.InspectPathRisk(
        Soldier, Path, ConcealmentReason, RemainingConcealmentChecks, RejectStep))
    {
        RejectReason = "concealment_" $ ConcealmentReason;
        return false;
    }
    GetVisibleThreats(Soldier, KnownEnemies);
    if (KnownEnemies.Length > 64)
    {
        RejectReason = "threat_limit";
        return false;
    }
    GetMeleeThreatReaches(Soldier, KnownEnemies, Reaches);
    GetThreatWeights(Soldier, KnownEnemies, Weights);
    OriginRisk = ExposureRisk(Soldier, Soldier.TileLocation, KnownEnemies, Reaches, Weights);
    for (Step = 1; Step < Path.Length; ++Step)
    {
        if (class'APX_HazardKnowledge'.static.HasBlockingHazard(Soldier, Path[Step]))
        {
            RejectReason = "tile_hazard";
            RejectStep = Step;
            return false;
        }
        if (!class'APX_FullIntel'.static.CanPlanAtTile(Soldier, Path[Step]))
        {
            RejectReason = "planning_blocked";
            RejectStep = Step;
            return false;
        }
        if (class'APX_ExplosiveCoverKnowledge'.static.InspectRiskAtTile(
            Soldier, Path[Step], KnownEnemies, RemainingTempoCoverChecks, ExplosionSnapshot, RejectReason) > 0.0)
        {
            if (RejectReason == "")
                RejectReason = "explosive_cover";
            RejectStep = Step;
            return false;
        }
        StepRisk = ExposureRisk(Soldier, Path[Step], KnownEnemies, Reaches, Weights);
        ExtraRisk = FMax(ExtraRisk, StepRisk - OriginRisk);
        // Only a measured reduction in a pending blast can fund extra
        // exposure. Charge the full peak cost in ScoreDetonationExit.
        if (ExtraRisk > 8.0 + FMin(12.0, FMax(0.0, AvoidedBlast) * 2.0))
        {
            RejectStep = Step;
            RejectReason = "exposure";
            return false;
        }
    }
    return true;
}

/** Score an estimated exit in action-value units using nominal damage and
 * health the soldier could lose. Cap the gain so urgent native orders can win.
 * LostAttack is AP eligibility loss on the current native target list.
 */
static function float ScoreDetonationExit(float Damage, float Health,
    float LostAttack, float MoveCost, float ExtraRisk)
{
    return FMin(135.0, Damage * 11.0 + FMin(42.0, Damage / FMax(1.0, Health) * 34.0))
        - FMax(0.0, LostAttack) * 0.5 - MoveCost * 0.65 - ExtraRisk * 1.5;
}

/** Mirror native movement AP thresholds over the whole selected path.
 * Return zero and identify the first failing step if a cost is missing or exceeds allowance.
 */
static function int ReadDetonationPathAP(X2ReachableTilesCache Cache,
    const out array<TTile> Path, float Mobility, int MaxAP,
    optional out string RejectReason, optional out int RejectStep, optional float CacheLimit)
{
    local int Step, CostAP;
    local float StepCost;

    RejectReason = "";
    RejectStep = 0;
    CostAP = 1;
    for (Step = 1; Step < Path.Length; ++Step)
    {
        StepCost = Cache.GetPathCostToTile(Path[Step]);
        if (StepCost > Mobility * float(CostAP))
            ++CostAP;
        if (StepCost <= 0.0 || StepCost > Mobility * float(CostAP) || CostAP > MaxAP
            || (CacheLimit > 0.0 && StepCost > CacheLimit))
        {
            RejectStep = Step;
            RejectReason = "ap_exceeded";
            if (StepCost <= 0.0 || Mobility <= 0.0)
                RejectReason = "unknown_cost";
            else if (CacheLimit > 0.0 && StepCost > CacheLimit && StepCost <= Mobility * float(MaxAP))
                RejectReason = "cache_cost_limit";
            return 0;
        }
    }
    return CostAP;
}

/** Label a previously rejected cumulative cost. A smaller cache radius need not mean missing AP. */
static function string DetonationCostReason(float Cost, float Mobility, int MaxAP)
{
    if (Cost <= 0.0 || Mobility <= 0.0)
        return "unknown_cost";
    if (Cost > Mobility * float(MaxAP))
        return "ap_exceeded";
    return "cache_cost_limit";
}

/** Format the two native tiles of a known failed edge. Step one starts at the soldier.
 * No placeholder coordinates for a whole-path refusal or an invalid step.
 */
static function string DescribeDetonationStep(const out array<TTile> Path, int Step, string RouteKind)
{
    if (Step < 1 || Step >= Path.Length)
        return "";
    return " reject_route=" $ RouteKind @ "reject_step=" $ Step
        @ "from_x=" $ Path[Step - 1].X @ "from_y=" $ Path[Step - 1].Y @ "from_z=" $ Path[Step - 1].Z
        @ "to_x=" $ Path[Step].X @ "to_y=" $ Path[Step].Y @ "to_z=" $ Path[Step].Z;
}

/** Keep up to twelve distinct unsampled endpoints from the same native list.
 * Start at the first gap in the ordered sample and inspect at most 24 entries.
 * This only copies XYZ values. No second enumeration or path queries.
 */
static function CollectUntriedExitTiles(const out array<TTile> Tiles,
    const out array<TTile> CheckedTiles, int FirstGap, TTile Origin, out array<TTile> Untried)
{
    local int Index;
    local TTile Tile;

    Untried.Length = 0;
    if (FirstGap < 0 || CheckedTiles.Length > 64)
        return;
    for (Index = FirstGap; Index < Min(Tiles.Length, FirstGap + 24); ++Index)
    {
        Tile = Tiles[Index];
        if (Tile == Origin || class'APX_PlantInteractionKnowledge'.static.ContainsTile(CheckedTiles, Tile)
            || class'APX_PlantInteractionKnowledge'.static.ContainsTile(Untried, Tile))
            continue;
        Untried.AddItem(Tile);
        if (Untried.Length == 12)
            break;
    }
}

/** A last exit requires complete clearance, even when partial Pinions
 * relief could earn an ordinary move score. Check the observed fuse boxes too.
 */
static function bool IsClearDetonationExit(APX_HazardKnowledge Hazards,
    TTile Tile, const out array<TTile> ReadyBounds)
{
    local float Risk, Damage;
    local int Centers, Coverage;

    Risk = Hazards.ReadDelayedRisk(Tile, Damage, Centers, Coverage);
    return Coverage > 0 && Risk == 0.0 && Damage == 0.0 && Centers == 0
        && !class'APX_ExplosiveCoverKnowledge'.static.IsInReadyExplosionBounds(Tile, ReadyBounds);
}

/** Return one affordable StandardMove that reduces measured delayed risk. Test up to
 * 64 endpoints and six native paths. The delayed outline is an endpoint cost;
 * CheckTimedObjectPath still checks every edge's destination for other risks.
 * ExitAP is the native blue/dash category. False leaves no route or AP claim.
 * Report the first rejected edge, otherwise the first failed built path,
 * otherwise a build or endpoint failure. ScanLimit records a separate search cap.
 * A last attempt uses only previously untried endpoints and up to two builds,
 * spending the remaining cover and concealment budgets of this comparison.
 * Reuse the same actor's BestNow and BestAfter values from the ordinary pass.
 */
static function bool ChooseDetonationExit(XComGameState_Unit Soldier,
    APX_HazardKnowledge Hazards, float Risk, const out array<StateObjectReference> VisibleEnemies,
    out int RemainingConcealment, out int RemainingCover,
    out array<TTile> Result, out int ExitAP, out float Score,
    optional APX_ExplosiveCoverKnowledge ExplosionSnapshot,
    optional out string ScanReason, optional out string ScanLimit, optional out string ScanEdge,
    optional out array<TTile> Untried, optional bool bCollectUntried, optional bool bLastAttempt,
    optional out float BestNow, optional out float BestAfter)
{
    local XGUnit Visualizer;
    local X2ReachableTilesCache Cache;
    local array<TTile> Tiles, Path, CheckedTiles, ReadyBounds;
    local TTile CacheOrigin, Tile;
    local float Mobility, MaxCost, Cost, Health, LostAttack, Value, ExtraRisk, Relief, CacheLimit;
    local int Count, Sample, Index, MaxAP, MoveAP, Probes, Sampled, RejectStep, FirstGap, ProbeLimit;
    local string RejectReason;
    local bool bCheckedPath;

    Result.Length = 0;
    ExitAP = 0;
    Score = -10000.0;
    ScanEdge = "";
    ScanLimit = "uncapped";
    if (!bLastAttempt)
        Untried.Length = 0;
    ScanReason = "move_unavailable";
    if (!Soldier.IsAbleToAct() || !HasLegalMove(Soldier))
        return false;
    ScanReason = "cover_budget";
    if (RemainingCover <= 0)
        return false;
    ScanReason = "cache_unavailable";
    Visualizer = XGUnit(Soldier.GetVisualizer());
    if (Visualizer == none || Visualizer.m_kReachableTilesCache == none)
        return false;
    Cache = Visualizer.m_kReachableTilesCache;
    Mobility = Visualizer.GetMobility();
    MaxAP = Min(2, Soldier.NumActionPointsForMoving());
    Cache.UpdateTileCacheIfNeeded();
    Cache.GetCacheOriginAndMaxCost(CacheOrigin, MaxCost);
    MaxCost = FMin(MaxCost, Mobility * float(MaxAP));
    if (CacheOrigin != Soldier.TileLocation)
        return false;
    if (MaxCost <= 0.0)
    {
        ScanReason = "unknown_cost";
        if (MaxAP <= 0)
            ScanReason = "no_move_ap";
        return false;
    }
    ProbeLimit = 6;
    if (bLastAttempt)
    {
        ScanReason = "unverified_landing";
        if (Untried.Length == 0 || Untried.Length > 12
            || !class'APX_ExplosiveCoverKnowledge'.static.ReadExitBounds(Soldier, ExplosionSnapshot, ReadyBounds))
            return false;
        Tiles = Untried;
        CacheLimit = MaxCost;
        ProbeLimit = 2;
    }
    else
        Cache.GetAllPathableTiles(Tiles, MaxCost);
    ScanReason = "no_candidate";
    Count = Min(64, Tiles.Length);
    Health = Soldier.GetCurrentStat(eStat_HP) + Soldier.GetCurrentStat(eStat_ShieldHP);
    if (!bLastAttempt)
        GetMoveAttackOptions(Soldier, VisibleEnemies, BestNow, BestAfter);
    for (Sample = 0; Sample < Count && Probes < ProbeLimit && RemainingCover > 0; ++Sample)
    {
        Index = (Sample * Max(0, Tiles.Length - 1)) / Max(1, Count - 1);
        Sampled = Sample + 1;
        Tile = Tiles[Index];
        if (bCollectUntried && !bLastAttempt)
        {
            CheckedTiles.AddItem(Tile);
            if (Index == FirstGap)
                ++FirstGap;
        }
        Cost = Cache.GetPathCostToTile(Tile);
        if (Cost <= 0.0 || Cost > MaxCost || Tile == CacheOrigin)
        {
            if (Tile != CacheOrigin && ScanReason == "no_candidate")
                ScanReason = DetonationCostReason(Cost, Mobility, MaxAP);
            continue;
        }
        if (!Hazards.CanReduceDelayedRisk(Tile, Risk, Relief))
            continue;
        if (bLastAttempt && !IsClearDetonationExit(Hazards, Tile, ReadyBounds))
        {
            if (ScanReason == "no_candidate")
                ScanReason = "unverified_landing";
            continue;
        }
        if (!Cache.IsTileReachable(Tile) || !IsKnownCombatTile(Tile)
            || !IsSupportedCombatDestination(Soldier, Tile))
        {
            if (ScanReason == "no_candidate")
                ScanReason = "endpoint_unavailable";
            continue;
        }
        MoveAP = 1;
        LostAttack = BestNow - BestAfter;
        if (Cost > Mobility)
            LostAttack = BestNow;
        Value = ScoreDetonationExit(Relief, Health, LostAttack, Cost, 0.0);
        if (Value <= Score)
            continue;
        ++Probes;
        Path.Length = 0;
        if (!Cache.BuildPathToTile(Tile, Path) || Path.Length < 2
            || Path[0] != CacheOrigin || Path[Path.Length - 1] != Tile)
        {
            if (!bCheckedPath)
                ScanReason = "path_unavailable";
            continue;
        }
        if (bLastAttempt && Path.Length - 1 > RemainingCover)
        {
            if (!bCheckedPath)
                ScanReason = "cover_budget";
            bCheckedPath = true;
            continue;
        }
        MoveAP = ReadDetonationPathAP(Cache, Path, Mobility, MaxAP, RejectReason, RejectStep, CacheLimit);
        if (MoveAP == 0
            || !CheckTimedObjectPath(Soldier, Path, ExtraRisk, RemainingConcealment, RemainingCover,
                ExplosionSnapshot, RejectReason, RejectStep, Relief))
        {
            if (!bCheckedPath || (ScanEdge == "" && RejectStep > 0))
            {
                ScanReason = RejectReason;
                ScanEdge = DescribeDetonationStep(Path, RejectStep, "scan");
            }
            bCheckedPath = true;
            continue;
        }
        if (MoveAP == 2)
            LostAttack = BestNow;
        Value = ScoreDetonationExit(Relief, Health, LostAttack, Cost, ExtraRisk);
        if (Value > Score)
        {
            Result = Path;
            ExitAP = MoveAP;
            Score = Value;
        }
    }
    if (ExitAP > 0)
    {
        ScanReason = "verified";
        ScanEdge = "";
    }
    else if (Sampled < Count && RemainingCover <= 0)
        ScanLimit = "cover_budget";
    else if (Sampled < Count && Probes >= ProbeLimit)
        ScanLimit = "probe_limit";
    else if (Tiles.Length > Count)
        ScanLimit = "sample_limit";
    if (bCollectUntried && !bLastAttempt && ExitAP == 0 && Sampled < Tiles.Length && RemainingCover > 0)
        CollectUntriedExitTiles(Tiles, CheckedTiles, FirstGap, CacheOrigin, Untried);
    return ExitAP > 0;
}

/** Value a strictly lower nominal grenade exposure. Discount this forecast
 * relative to the same relief from a confirmed delayed detonation.
 */
static function float ScoreControlledGrenadeDispersal(float Before, float After,
    float Health, float LostAttack, float MoveCost, float ExtraRisk)
{
    if (After < 0.0 || After >= Before)
        return -10000.0;
    return FMin(100.0, 0.85 * ScoreDetonationExit(Before - After, Health, LostAttack, MoveCost, ExtraRisk));
}

/** Score up to 64 available endpoints and verify up to six native paths.
 * Legal blue and dash moves compete on nominal relief and retained own attacks.
 * Check every step for existing route hazards, exposure and concealment.
 */
static function bool ChooseControlledGrenadeDispersal(XComGameState_Unit Soldier,
    APX_ControlledGrenadeThreat Forecast, float Before,
    const out array<StateObjectReference> VisibleEnemies, const out array<TTile> BlockedEndpoints,
    out int RemainingConcealment, out int RemainingCover, out array<TTile> Result, out float Score,
    optional APX_ExplosiveCoverKnowledge ExplosionSnapshot)
{
    local XGUnit Visualizer;
    local X2ReachableTilesCache Cache;
    local array<TTile> Tiles, Path;
    local TTile CacheOrigin, Tile;
    local float Mobility, MaxCost, Cost, Health, BestNow, BestAfter, After, LostAttack, ExtraRisk, Value;
    local int Count, Sample, Index, MaxAP, MoveAP, Probes;

    Result.Length = 0;
    Score = -10000.0;
    if (Before <= 0.0 || !Soldier.IsAbleToAct() || !HasLegalMove(Soldier) || RemainingCover <= 0)
        return false;
    Visualizer = XGUnit(Soldier.GetVisualizer());
    if (Visualizer == none || Visualizer.m_kReachableTilesCache == none)
        return false;
    Cache = Visualizer.m_kReachableTilesCache;
    Mobility = Visualizer.GetMobility();
    MaxAP = Min(2, Soldier.NumActionPointsForMoving());
    Cache.UpdateTileCacheIfNeeded();
    Cache.GetCacheOriginAndMaxCost(CacheOrigin, MaxCost);
    MaxCost = FMin(MaxCost, Mobility * float(MaxAP));
    if (CacheOrigin != Soldier.TileLocation || MaxCost <= 0.0)
        return false;
    Cache.GetAllPathableTiles(Tiles, MaxCost);
    Count = Min(64, Tiles.Length);
    Health = Soldier.GetCurrentStat(eStat_HP) + Soldier.GetCurrentStat(eStat_ShieldHP);
    GetMoveAttackOptions(Soldier, VisibleEnemies, BestNow, BestAfter);
    for (Sample = 0; Sample < Count && Probes < 6 && RemainingCover > 0; ++Sample)
    {
        Index = (Sample * Max(0, Tiles.Length - 1)) / Max(1, Count - 1);
        Tile = Tiles[Index];
        After = Forecast.EstimateRisk(Soldier.ObjectID, Tile);
        if (After < 0.0 || After >= Before || RoutineEndpointBlocked(Tile, BlockedEndpoints, true, 0)
            || !Cache.IsTileReachable(Tile)
            || !IsKnownCombatTile(Tile) || !IsSupportedCombatDestination(Soldier, Tile))
            continue;
        Cost = Cache.GetPathCostToTile(Tile);
        if (Cost <= 0.0 || Cost > MaxCost)
            continue;
        LostAttack = BestNow - BestAfter;
        if (Cost > Mobility)
            LostAttack = BestNow;
        if (ScoreControlledGrenadeDispersal(Before, After, Health, LostAttack, Cost, 0.0) <= Score)
            continue;
        ++Probes;
        Path.Length = 0;
        if (!Cache.BuildPathToTile(Tile, Path) || Path.Length < 2 || Path.Length > 64
            || Path[0] != CacheOrigin || Path[Path.Length - 1] != Tile)
            continue;
        MoveAP = ReadDetonationPathAP(Cache, Path, Mobility, MaxAP);
        if (MoveAP == 0
            || !CheckTimedObjectPath(Soldier, Path, ExtraRisk, RemainingConcealment, RemainingCover, ExplosionSnapshot))
            continue;
        if (MoveAP == 2)
            LostAttack = BestNow;
        Value = ScoreControlledGrenadeDispersal(Before, After, Health, LostAttack, Cost, ExtraRisk);
        if (Value > Score)
        {
            Result = Path;
            Score = Value;
        }
    }
    return Result.Length > 1 && Forecast.IsCurrent();
}

/**
 * Return an affordable blue prefix toward the unplanted X4 site.
 * Battle and timer are read by the controller during this decision.
 * The normal dispatcher still validates the selected route.
 */
static function bool ChooseTimedBerserkerObjective(XComGameState_Unit Soldier,
    XComGameState_BattleData Battle, int TimerTurns, out array<TTile> Path,
    out float Score, out string Reason, out int RemainingConcealmentChecks,
    out int RemainingTempoCoverChecks,
    optional APX_ExplosiveCoverKnowledge ExplosionSnapshot)
{
    local XGUnit Visualizer;
    local TTile GoalTile;
    local string GoalSource;
    local float Progress, ExtraRisk;

    Path.Length = 0;
    Score = -10000.0;
    Reason = "timed_x4_not_applicable";
    if (Soldier == none || Soldier.GetMyTemplateName() != 'BerserkerMP'
        || Soldier.NumActionPointsForMoving() < 1 || !Soldier.IsAbleToAct()
        || !HasLegalMove(Soldier) || ShouldEvacuate(Soldier) || HasBleedingSquadmate(Soldier)
        || Battle == none || Battle.MapData.ActiveMission.sType != "SabotageTransmitter"
        || class'APX_PlantInteractionKnowledge'.static.NativePlantObjectivePhase(Battle) != 0
        || TimerTurns <= 0 || TimerTurns > 4
        || !class'APX_FullIntel'.default.EnableFullIntel || !default.PrioritizeBerserkerSabotage)
        return false;
    Reason = "no_verified_x4_goal";
    if (!FindBerserkerSabotageGoal(Soldier, Battle, GoalTile, GoalSource))
        return false;
    Visualizer = XGUnit(Soldier.GetVisualizer());
    if (Visualizer == none || Visualizer.m_kReachableTilesCache == none)
    {
        Reason = "native_cache_missing";
        return false;
    }
    Visualizer.m_kReachableTilesCache.UpdateTileCacheIfNeeded();
    Reason = "no_native_prefix";
    if (!ChooseRoutePrefix(Soldier, Visualizer, GoalTile, Path)
        || Path.Length <= 1 || Path.Length > 32 || Path[0] != Soldier.TileLocation)
    {
        Path.Length = 0;
        return false;
    }
    Progress = TileDistance(Soldier.TileLocation, GoalTile)
        - TileDistance(Path[Path.Length - 1], GoalTile);
    Reason = "no_verified_goal_progress";
    if (Progress >= 1.0)
    {
        Reason = "unsafe_native_path";
        if (CheckTimedObjectPath(Soldier, Path, ExtraRisk, RemainingConcealmentChecks,
            RemainingTempoCoverChecks, ExplosionSnapshot))
        {
            Score = ScoreTimedBerserkerLastAP(Progress, TimerTurns, ExtraRisk, true);
            Reason = Soldier.NumActionPoints() == 1 ? "timed_x4_native_one_ap" : "timed_x4_native_blue";
            return Score > 0.0;
        }
    }
    Path.Length = 0;
    return false;
}

// The distance heuristic can get stuck behind a wall: a real route may first
// move away from its goal. Use the game's unrestricted A* only for planning,
// then rebuild a blue-range prefix from the actual reachable cache for dispatch.
static function bool ChooseRoutePrefix(XComGameState_Unit UnitState,
    XGUnit UnitVisualizer, TTile GoalTile, out array<TTile> Path,
    optional bool bCombatRoute, optional APX_RouteTempo RouteTempo,
    optional int CurrentTurn, optional bool bQuietApproach)
{
    local array<TTile> FullPath, CandidatePath;
    local int Index, PathIndex;
    local bool bSafe, bRequireSupport;
    local bool bQuiet, bFoundQuiet;
    local float StartSupport, PathCost, CandidateValue, BestValue;

    Path.Length = 0;
    bRequireSupport = !ShouldEvacuate(UnitState);
    StartSupport = NearestSupportDistance(UnitState, UnitState.TileLocation);
    BestValue = -1000000.0;
    if (!class'X2PathSolver'.static.BuildPath(UnitState,
        UnitState.TileLocation, GoalTile, FullPath, false))
        return false;
    for (Index = FullPath.Length - 1; Index > 0; --Index)
    {
        if (TileDistance(FullPath[Index], UnitState.TileLocation) < 1
            || (bCombatRoute && !IsSupportedCombatDestination(UnitState, FullPath[Index]))
            || !UnitVisualizer.m_kReachableTilesCache.IsTileReachable(FullPath[Index]))
            continue;
        PathCost = UnitVisualizer.m_kReachableTilesCache.GetPathCostToTile(FullPath[Index]);
        if (PathCost < 0.0 || PathCost > UnitVisualizer.GetMobility()
            || (bRequireSupport && !IsSupportedAdvanceDestination(StartSupport,
                NearestSupportDistance(UnitState, FullPath[Index]))))
            continue;
        CandidatePath.Length = 0;
        if (!UnitVisualizer.m_kReachableTilesCache.BuildPathToTile(FullPath[Index], CandidatePath)
            || CandidatePath.Length < 2)
            continue;
        bSafe = true;
        for (PathIndex = 1; PathIndex < CandidatePath.Length; ++PathIndex)
        {
            if (class'APX_HazardKnowledge'.static.HasBlockingHazard(UnitState, CandidatePath[PathIndex])
                || (bRequireSupport && !IsSupportedAdvanceStep(StartSupport,
                    NearestSupportDistance(UnitState, CandidatePath[PathIndex]))))
            {
                bSafe = false;
                break;
            }
        }
        if (bSafe)
        {
            CandidateValue = AdvanceEndpointScore(float(Index),
                AdvanceCoverLevel(UnitState, FullPath[Index], GoalTile));
            CandidateValue += SquadPositionScore(UnitState, FullPath[Index]);
            if (RouteTempo != none && !bCombatRoute)
                CandidateValue -= RouteTempo.PenaltyFor(
                    UnitState.ObjectID, GoalTile, FullPath[Index], CurrentTurn);
            // Compare actual rebuilt paths. Prefer stopping before a closed
            // door or window rather than guessing an edge from a smoothed point.
            bQuiet = bQuietApproach && UnitState.IsConcealed()
                && class'APX_DoorCrossing'.static.CrossingRisk(UnitState, CandidatePath) == 0;
            if ((bQuiet && !bFoundQuiet) || (bQuiet == bFoundQuiet && CandidateValue > BestValue))
            {
                bFoundQuiet = bQuiet;
                BestValue = CandidateValue;
                Path = CandidatePath;
            }
        }
    }
    return Path.Length > 1;
}

/** Sample one possible ongoing poison tick. Zero includes confirmed absence.
 * A negative value denotes unknown duration or damage. Leaving a cloud does
 * not remove an existing effect, nor guarantee that another tick will fire.
 */
private static function int PoisonExitTick(XComGameState_Unit Soldier, int HistoryIndex,
    out string ClockEvidence)
{
    local int EffectID, Remaining, TickDamage;
    local name ClockUnit;

    ClockEvidence = "poison_clock=unknown";
    if (!class'APX_UnitStats'.static.ReadActivePoisonEffect(`XCOMHISTORY, HistoryIndex,
        Soldier.ObjectID, EffectID))
        return -1;
    if (EffectID == 0)
    {
        ClockEvidence = "poison_clock=absent";
        return 0;
    }
    if (!class'APX_UnitStats'.static.ReadActivePoisonClock(`XCOMHISTORY, HistoryIndex,
            Soldier.ObjectID, EffectID, Remaining, ClockUnit)
        || ClockUnit == 'unknown' || (ClockUnit != 'infinite' && Remaining <= 0))
        return -1;
    ClockEvidence = "poison_clock=" $ ClockUnit;
    if (ClockUnit != 'infinite')
        ClockEvidence = ClockEvidence @ "poison_remaining=" $ Remaining;
    if (!class'APX_UnitStats'.static.ReadActivePoisonTickDamage(`XCOMHISTORY, HistoryIndex,
            Soldier.ObjectID, EffectID, TickDamage))
        return -1;
    return TickDamage;
}

/** Nominal single impact in HP before spread, criticals and conditional
 * bonuses. Count the primary effect only, even when a cone repeats it on
 * the multi-target list. Unsupported effects leave damage unknown.
 */
static function float PoisonMeleeHit(XComGameState_Ability Ability, float Armor)
{
    local X2Effect Effect;
    local X2Effect_ApplyWeaponDamage Hit;
    local XComGameState_Item Item;
    local X2WeaponTemplate Weapon;
    local int Power, Pierce;

    if (Ability == none || Ability.GetMyTemplate() == none
        || Ability.GetMyTemplate().AbilityTargetEffects.Length > 16)
        return -1.0;
    foreach Ability.GetMyTemplate().AbilityTargetEffects(Effect)
    {
        Hit = X2Effect_ApplyWeaponDamage(Effect);
        if (Hit == none || Hit.Class != class'X2Effect_ApplyWeaponDamage'
            || !Hit.bApplyOnHit || Hit.DamageTag != '' || Hit.TargetConditions.Length > 0
            || Hit.ApplyChance != 0 || Hit.ApplyChanceFn != none)
            continue;
        Power = Hit.EffectDamageValue.Damage;
        Pierce = Hit.EffectDamageValue.Pierce;
        if (!Hit.bIgnoreBaseDamage && Ability.SourceWeapon.ObjectID > 0)
        {
            Item = Ability.GetSourceWeapon();
            if (Item == none || Item.OwnerStateObject.ObjectID != Ability.OwnerStateObject.ObjectID)
                return -1.0;
            Weapon = X2WeaponTemplate(Item.GetMyTemplate());
            if (Weapon == none)
                return -1.0;
            Power += Weapon.BaseDamage.Damage;
            Pierce += Weapon.BaseDamage.Pierce;
        }
        if (Power <= 0)
            continue;
        if (Hit.bIgnoreArmor)
            Armor = 0.0;
        return class'APX_CombatPlanner'.static.PreviewDamageAfterArmor(
            float(Power), Armor, float(Max(0, Pierce)), 1);
    }
    return -1.0;
}

/** Access only the native terrain-cost cache for a known full-intel contact
 * at its current position. Shared by poison and last-soldier forecasts.
 * The cache's maximum never supplies an AP budget.
 */
static function X2ReachableTilesCache PoisonApproachCache(XComGameState_Unit Enemy)
{
    local XGUnit Visualizer;
    local TTile Origin;
    local float CacheLimit;

    if (!class'APX_FullIntel'.default.EnableFullIntel || Enemy.UnitSize != 1)
        return none;
    Visualizer = XGUnit(Enemy.GetVisualizer());
    if (Visualizer == none || Visualizer.m_kReachableTilesCache == none)
        return none;
    Visualizer.m_kReachableTilesCache.UpdateTileCacheIfNeeded();
    Visualizer.m_kReachableTilesCache.GetCacheOriginAndMaxCost(Origin, CacheLimit);
    if (Origin != Enemy.TileLocation || CacheLimit <= 0.0)
        return none;
    return Visualizer.m_kReachableTilesCache;
}

/** Build the ordinary aligned reach array and at most four nearby detailed
 * approaches in one pass. Each attack keeps its own range and move allowance.
 * The outer cone radius bounds exposure. Its axial length bounds a direct probe.
 */
private static function GatherPoisonApproaches(XComGameState_Unit Soldier, float BlueMobility,
    const out array<StateObjectReference> Enemies, out array<float> Reaches,
    out array<PoisonMeleeProfile> Profiles)
{
    local XComGameState_Unit Enemy;
    local XComGameState_Ability Ability;
    local X2AbilityMultiTarget_Cone Cone;
    local PoisonMeleeProfile Profile;
    local int Index, MoveAP;
    local float StrikeTiles, BlueTiles;

    Profiles.Length = 0;
    Reaches.Length = Enemies.Length;
    BlueTiles = BlueMobility * class'XComWorldData'.const.WORLD_METERS_TO_UNITS_MULTIPLIER
        / class'XComWorldData'.const.WORLD_StepSize;
    for (Index = 0; Index < Enemies.Length; ++Index)
    {
        Reaches[Index] = -1.0;
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Enemies[Index].ObjectID));
        if (Enemy == none || !Enemy.IsAlive() || Enemy.IsIncapacitated() || Enemy.bRemovedFromPlay
            || !Soldier.IsEnemyUnit(Enemy) || !Enemy.IsMeleeOnly())
            continue;
        Reaches[Index] = GetMeleeThreatReach(Enemy, Ability, StrikeTiles, MoveAP);
        if (Reaches[Index] < 0.0 || Ability == none || Profiles.Length >= 4
            || TileDistance(Soldier.TileLocation, Enemy.TileLocation) > Reaches[Index] + BlueTiles + 1.0)
            continue;
        Profile.Origin = Enemy.TileLocation;
        Profile.ReachTiles = Reaches[Index];
        Profile.StrikeTiles = StrikeTiles;
        Cone = X2AbilityMultiTarget_Cone(Ability.GetMyTemplate().AbilityMultiTargetStyle);
        if (Cone != none)
            Profile.StrikeTiles = FMin(StrikeTiles,
                Cone.GetConeLength(Ability) / class'XComWorldData'.const.WORLD_StepSize);
        Profile.MoveBudget = float(MoveAP) * FMax(0.0, Enemy.GetCurrentStat(eStat_Mobility));
        Profile.NominalHit = PoisonMeleeHit(Ability, Soldier.GetArmorMitigationForUnitFlag());
        Profile.Cache = none;
        if (Profile.MoveBudget > 0.0)
            Profile.Cache = PoisonApproachCache(Enemy);
        Profiles.AddItem(Profile);
    }
}

/** Probe one point on the direct approach, rounded inward to the attack radius.
 * A cached route cost is evidence of a possible approach in the present map.
 * A missing, long or obstructed sample says nothing about alternative paths.
 */
private static function float PoisonApproachCost(XComGameState_Unit Soldier, TTile Destination,
    const out PoisonMeleeProfile Profile, float Distance)
{
    local TTile FromTile;
    local float Cost, Fraction;
    local GameRulesCache_VisibilityInfo Visibility;

    if (Destination.Z != Profile.Origin.Z || Profile.StrikeTiles <= 0.0 || Distance <= 0.0)
        return -1.0;
    FromTile = Profile.Origin;
    Cost = 0.0;
    if (Distance > Profile.StrikeTiles)
    {
        if (Profile.Cache == none || Profile.MoveBudget <= 0.0)
            return -1.0;
        Fraction = Profile.StrikeTiles / Distance;
        FromTile.X = Destination.X + int(float(Profile.Origin.X - Destination.X) * Fraction);
        FromTile.Y = Destination.Y + int(float(Profile.Origin.Y - Destination.Y) * Fraction);
        if (FromTile == Destination || FromTile == Profile.Origin
            || !class'APX_FullIntel'.static.CanPlanAtTile(Soldier, FromTile)
            || !Profile.Cache.IsTileReachable(FromTile))
            return -1.0;
        Cost = Profile.Cache.GetPathCostToTile(FromTile);
        if (!(Cost > 0.0 && Cost <= Profile.MoveBudget))
            return -1.0;
    }
    if (!class'APX_FullIntel'.static.CanPlanAtTile(Soldier, FromTile)
        || TileDistance(FromTile, Destination) > Profile.StrikeTiles
        || !`XWORLD.CanSeeTileToTile(FromTile, Destination, Visibility)
        || !Visibility.bVisibleDefaultToDefault)
        return -1.0;
    return Cost;
}

/** Bounded additional ranking cost for a possible melee hit plus one poison
 * tick. Movement slack distinguishes tiles within the same exposure floor.
 * A negative cost retains geometric caution, not a claim that the path is clear.
 */
private static function float PoisonApproachPenalty(float Distance, float Reach, float Strike,
    float Cost, float Budget, float Hit, float Health, int TickDamage)
{
    local float Weight, Severity, RemainingHealth;

    if (Reach < 0.0 || Distance > Reach || Health <= 0.0)
        return 0.0;
    RemainingHealth = FMax(1.0, Health - float(Max(0, TickDamage)));
    Severity = 12.0;
    if (Hit > 0.0)
    {
        Severity = 6.0 + 10.0 * FMin(1.0, Hit / RemainingHealth);
        if (Hit >= RemainingHealth)
            Severity += 8.0;
    }
    Weight = 0.4 + 0.25 * FClamp((Reach - Distance) / FMax(1.0, Reach - Strike), 0.0, 1.0);
    if (Cost >= 0.0 && Cost <= Budget)
        Weight = 1.0 - 0.3 * Cost / FMax(1.0, Budget);
    return Weight * Severity;
}

/** Keep the strongest sampled pressure on this exit without summing it
 * again for every contact already included in the ordinary exposure score.
 */
private static function EvaluatePoisonApproaches(XComGameState_Unit Soldier, TTile Destination,
    const out array<PoisonMeleeProfile> Profiles, float Health, int TickDamage, out PoisonExitRisk Result)
{
    local PoisonMeleeProfile Profile;
    local float Distance, Cost, Penalty;

    Result.Basis = "no_profile";
    if (Profiles.Length > 0)
        Result.Basis = "outside_sample";
    Result.Penalty = 0.0;
    Result.MoveCost = -1.0;
    Result.Budget = 0.0;
    Result.Hit = -1.0;
    Result.Distance = -1.0;
    Result.Reach = -1.0;
    foreach Profiles(Profile)
    {
        Distance = TileDistance(Profile.Origin, Destination);
        if (Distance > Profile.ReachTiles)
            continue;
        Cost = PoisonApproachCost(Soldier, Destination, Profile, Distance);
        Penalty = PoisonApproachPenalty(Distance, Profile.ReachTiles, Profile.StrikeTiles,
            Cost, Profile.MoveBudget, Profile.NominalHit, Health, TickDamage);
        if (Penalty <= Result.Penalty)
            continue;
        Result.Basis = "unverified";
        if (Cost == 0.0)
            Result.Basis = "in_place";
        else if (Cost > 0.0)
            Result.Basis = "cached_cost";
        Result.Penalty = Penalty;
        Result.Hit = Profile.NominalHit;
        Result.MoveCost = Cost;
        Result.Budget = Profile.MoveBudget;
        Result.Distance = Distance;
        Result.Reach = Profile.ReachTiles;
    }
}

/** Base utility before checking the endpoint. The exposure veto is final.
 * A lost current action is charged once, based on the projected blue AP spend.
 */
static function float ScorePoisonEscape(float CurrentRisk, float CandidateRisk,
    float HealthFraction, float LostAttackValue, float PathCost)
{
    if (CandidateRisk > CurrentRisk + 3.0)
        return -10000.0;
    // Leaving prevents continued cloud contact; it does not cure Poisoned.
    // Keep a sure valuable attack and urgent objective/rescue in competition.
    return 78.0 + (1.0 - FClamp(HealthFraction, 0.0, 1.0)) * 16.0
        + FMin(20.0, FMax(0.0, CurrentRisk - CandidateRisk) * 0.5)
        - FMax(0.0, LostAttackValue) * 0.5 - FMax(0.0, PathCost) * 0.5;
}

/** Deduct melee pressure and the lost part of the AP-qualified offer.
 * A blocked lane loses its remaining half-weight in ScorePoisonEscape.
 * Unknown primary geometry keeps the existing bounded uncertainty cost.
 * Only a confirmed alternative can restore part of a lost lane.
 */
private static function float PoisonExitRank(float Value, float Penalty, float AfterAP, int Lane,
    optional float BackupAP, optional int BackupLane)
{
    local float LostLane;

    if (Lane > 0 || AfterAP <= 0.0)
        return Value - Penalty;
    LostLane = AfterAP * 0.5;
    if (Lane < 0)
        LostLane = FMin(3.0, AfterAP * 0.125);
    if (BackupLane > 0 && BackupAP > 0.0)
        LostLane = FMin(LostLane, FMax(0.0, AfterAP - BackupAP) * 0.5);
    return Value - Penalty - LostLane;
}

/** Prefer a safer exit with a retained shot before exposure can refresh. */
static function float PoisonLaneTempo(int Tick, int Lane, float AttackValue, float OriginRisk, float EndRisk)
{
    if (Tick <= 0 || Lane <= 0 || AttackValue <= 0.0 || EndRisk >= OriginRisk)
        return 0.0;
    return FMin(3.0, AttackValue * 0.05);
}

/** Describe the proposed blue exit, before competition with other orders.
 * The marker exposes no enemy identity, current readiness or private intent.
 */
private static function string DescribePoisonExit(int UnitID, TTile Destination,
    const out PoisonExitRisk Risk, int TickDamage, float Now, float AfterAP, int Lane,
    float BaseScore, float Rank, float Score, string ClockEvidence, float BackupAP, int BackupLane)
{
    return "unit=" $ UnitID @ "end_x=" $ Destination.X @ "end_y=" $ Destination.Y
        @ "end_z=" $ Destination.Z @ "approach=" $ Risk.Basis @ "cost=" $ Risk.MoveCost
        @ "move_budget=" $ Risk.Budget @ "distance=" $ Risk.Distance @ "reach=" $ Risk.Reach
        @ "nominal_hit=" $ Risk.Hit @ "possible_tick=" $ TickDamage @ "melee_penalty=" $ Risk.Penalty
        @ "attack_now=" $ Now @ "attack_after_ap=" $ AfterAP @ "remote_lane=" $ Lane
        @ "score=" $ Score @ "exit_rank=" $ Rank @ "base_score=" $ BaseScore
        @ "lost_attack_ap_value=" $ FMax(0.0, Now - AfterAP)
        @ "lane_penalty=" $ FMax(0.0, BaseScore - Risk.Penalty - Rank)
        @ "backup_after_ap=" $ BackupAP @ "backup_lane=" $ BackupLane @ ClockEvidence;
}

/** Verify the exact native path. Only an unbroken prefix of the starting
 * poison field may be crossed, and the final tile must be clean.
 */
private static function bool IsCleanPoisonExit(XComGameState_Unit UnitState,
    const out array<TTile> CandidatePath, TTile Tile, bool bRequireSupport, float Support)
{
    local int Step;
    local bool bReachedCleanTile;

    if (CandidatePath.Length < 2 || CandidatePath.Length > 64
        || CandidatePath[0] != UnitState.TileLocation || CandidatePath[CandidatePath.Length - 1] != Tile)
        return false;
    bReachedCleanTile = false;
    for (Step = 1; Step < CandidatePath.Length; ++Step)
    {
        if (!IsKnownCombatTile(CandidatePath[Step])
            || !class'X2TacticalVisibilityHelpers'.static.CanSquadSeeLocation(
                UnitState.GetAssociatedPlayerID(), CandidatePath[Step])
            || (bRequireSupport && !IsSupportedAdvanceStep(Support,
                NearestSupportDistance(UnitState, CandidatePath[Step]))))
            return false;
        if (class'APX_HazardKnowledge'.static.CanCrossStartingPoisonTile(
            UnitState, CandidatePath[Step], bReachedCleanTile))
            continue;
        if (class'APX_HazardKnowledge'.static.HasBlockingHazard(UnitState, CandidatePath[Step]))
            return false;
        bReachedCleanTile = true;
    }
    return bReachedCleanTile;
}

/** Compare legal blue paths out of a harmful cloud in one tactical snapshot.
 * Order destinations by their unrounded rank. Carry both risk deductions
 * into squad scoring, preserving the existing constructive action threshold.
 * No penalty can admit a rejected route or suppress the only useful exit.
 */
static function bool ChoosePoisonEscape(XComGameState_Unit UnitState,
    out array<TTile> Path, out float Score, optional APX_MissionRecorder Recorder)
{
    local XGUnit Visualizer;
    local XComGameStateHistory History;
    local XComWorldData World;
    local XComGameState Frame;
    local string ClockEvidence;
    local XComGameState_Ability RetainedAbility, BackupAbility;
    local XComGameState_Unit RetainedTarget, BackupTarget;
    local array<PoisonMeleeProfile> Profiles;
    local PoisonExitRisk ExitRisk, BestExitRisk;
    local array<TTile> Tiles, CandidatePath;
    local array<StateObjectReference> Enemies;
    local array<float> Reaches, Weights;
    local TTile Tile;
    local int Sample, Index, Count;
    local int HistoryIndex, Rebuilds, TickDamage, Lane, BestLane, BackupLane, BestBackupLane;
    local float Rank, BestRank, BestBase, EffectiveHP, BackupAfter;
    local float CurrentRisk, Risk, Cost, Value, Support, Health, BestNow, BestAfter;
    local bool bRequireSupport;

    Path.Length = 0;
    Score = -10000.0;
    History = `XCOMHISTORY;
    World = `XWORLD;
    if (History == none || World == none || UnitState == none || !UnitState.IsAbleToAct() || !HasLegalMove(UnitState)
        || !class'APX_HazardKnowledge'.static.NeedsPoisonEscape(UnitState))
        return false;
    HistoryIndex = History.GetCurrentHistoryIndex();
    Frame = History.GetGameStateFromHistory(HistoryIndex);
    if (Frame == none || History.GetGameStateForObjectID(UnitState.ObjectID) != UnitState)
        return false;
    Rebuilds = World.NumRebuilds;
    Visualizer = XGUnit(UnitState.GetVisualizer());
    if (Visualizer == none || Visualizer.m_kReachableTilesCache == none)
        return false;
    Visualizer.m_kReachableTilesCache.UpdateTileCacheIfNeeded();
    Visualizer.m_kReachableTilesCache.GetAllPathableTiles(Tiles, Visualizer.GetMobility());
    Count = Min(Tiles.Length, Clamp(default.MaxCandidateTiles, 1, 256));
    GetVisibleThreats(UnitState, Enemies);
    GatherPoisonApproaches(UnitState, Visualizer.GetMobility(), Enemies, Reaches, Profiles);
    GetThreatWeights(UnitState, Enemies, Weights);
    CurrentRisk = ExposureRisk(UnitState, UnitState.TileLocation, Enemies, Reaches, Weights);
    Support = NearestSupportDistance(UnitState, UnitState.TileLocation);
    bRequireSupport = !ShouldEvacuate(UnitState);
    Health = UnitState.GetCurrentStat(eStat_HP) / FMax(1.0, UnitState.GetMaxStat(eStat_HP));
    EffectiveHP = UnitState.GetCurrentStat(eStat_HP) + UnitState.GetCurrentStat(eStat_ShieldHP);
    TickDamage = PoisonExitTick(UnitState, HistoryIndex, ClockEvidence);
    // The origin is a proven harmful cloud even when the previous effect
    // ended. Do not promise zero damage on the way out or subtract aim twice.
    if (TickDamage == 0)
    {
        ClockEvidence = ClockEvidence @ "reapplication=possible";
        TickDamage = -1;
    }
    GetMoveAttackOptions(UnitState, Enemies, BestNow, BestAfter, none, RetainedAbility, RetainedTarget,
        BackupAfter, BackupAbility, BackupTarget);
    BestRank = -10000.0;
    for (Sample = 0; Sample < Count; ++Sample)
    {
        Index = (Sample * Max(0, Tiles.Length - 1)) / Max(1, Count - 1);
        Tile = Tiles[Index];
        Cost = Visualizer.m_kReachableTilesCache.GetPathCostToTile(Tile);
        if (Tile == UnitState.TileLocation || Cost < 0.0 || Cost > Visualizer.GetMobility()
            || !IsKnownCombatTile(Tile) || !IsSupportedCombatDestination(UnitState, Tile)
            || class'APX_HazardKnowledge'.static.HasBlockingHazard(UnitState, Tile)
            || (bRequireSupport && !IsSupportedAdvanceDestination(Support,
                NearestSupportDistance(UnitState, Tile))))
            continue;
        Risk = ExposureRisk(UnitState, Tile, Enemies, Reaches, Weights);
        Value = ScorePoisonEscape(CurrentRisk, Risk, Health, FMax(0.0, BestNow - BestAfter), Cost);
        if (Value + 3.0 <= BestRank)
            continue;
        EvaluatePoisonApproaches(UnitState, Tile, Profiles, EffectiveHP, TickDamage, ExitRisk);
        Lane = class'APX_RepositionPlanner'.static.PoisonExitShotLane(UnitState, Tile, RetainedAbility, RetainedTarget);
        BackupLane = -1;
        if (Lane <= 0 && BackupAfter > 0.0)
            BackupLane = class'APX_RepositionPlanner'.static.PoisonExitShotLane(UnitState, Tile, BackupAbility, BackupTarget);
        // Preserve the option to fire after leaving while a tick is still
        // active. No bonus when AP, the remote lane or the tick is unknown.
        Value += PoisonLaneTempo(TickDamage, Lane, BestAfter, CurrentRisk, Risk);
        Rank = PoisonExitRank(Value, ExitRisk.Penalty, BestAfter, Lane, BackupAfter, BackupLane);
        if (Rank <= BestRank)
            continue;
        CandidatePath.Length = 0;
        if (Visualizer.m_kReachableTilesCache.BuildPathToTile(Tile, CandidatePath)
            && IsCleanPoisonExit(UnitState, CandidatePath, Tile, bRequireSupport, Support))
        {
            Path = CandidatePath;
            BestBase = Value;
            BestRank = Rank;
            BestLane = Lane;
            BestBackupLane = BackupLane;
            BestExitRisk = ExitRisk;
        }
    }
    if (History != `XCOMHISTORY || HistoryIndex != History.GetCurrentHistoryIndex()
        || History.GetGameStateFromHistory(HistoryIndex) != Frame
        || World != `XWORLD || World.NumRebuilds != Rebuilds)
    {
        Path.Length = 0;
        return false;
    }
    // Value is an upper bound for pruning only. A second exit must not
    // change the score of the same selected route. Apply the floor once,
    // after ranking, so it cannot hide differences between poor endpoints.
    if (Path.Length > 1)
        Score = ApplyConstructiveSoftPenalty(BestBase, BestBase - BestRank);
    if (Recorder != none && Path.Length > 1)
        Recorder.Marker("poison_exit_candidate", DescribePoisonExit(UnitState.ObjectID, Path[Path.Length - 1],
            BestExitRisk, TickDamage, BestNow, BestAfter, BestLane, BestBase, BestRank, Score, ClockEvidence,
            BackupAfter, BestBackupLane));
    return Path.Length > 1;
}

// Current-state exposure, not a guarantee of future enemy movements.
// All tiles of BOTH native BLUE paths must stay within a small current-risk
// margin, bounded to 64 tiles; no native attack/AI decision is simulated.
static function bool IsRoutineBlueExposureAllowed(float StartRisk, float PathRisk)
{
    return PathRisk <= StartRisk + 3.0;
}

/** Reject the first unsafe step. Return the peak over all traversed steps on success. */
static function bool BlueRouteExposureSafe(XComGameState_Unit UnitState,
    const out array<TTile> Path, array<StateObjectReference> VisibleEnemies,
    const out array<float> MeleeThreatReaches,
    const out array<float> ThreatWeights, float StartRisk, optional out float PeakRisk)
{
    local int Index;
    local float StepRisk;

    PeakRisk = 0.0;
    if (UnitState == none || Path.Length < 2 || Path.Length > 64)
        return false;
    for (Index = 1; Index < Path.Length; ++Index)
    {
        StepRisk = ExposureRisk(UnitState, Path[Index], VisibleEnemies, MeleeThreatReaches, ThreatWeights);
        if (!IsRoutineBlueExposureAllowed(StartRisk, StepRisk))
            return false;
        if (StepRisk > PeakRisk)
            PeakRisk = StepRisk;
    }
    return true;
}

// Real current explosive-cover risk must also be checked along the WHOLE
// accelerated blue path. A missing/short budget is Unknown, never Clear.
// The existing RiskAtTile is read-only; the same counter is shared by all
// own units and candidate paths for this one Controller decision.
static function bool BlueRouteExplosiveSafe(XComGameState_Unit UnitState,
    const out array<TTile> Path,
    const out array<StateObjectReference> VisibleEnemies,
    out int RemainingTempoCoverChecks,
    optional APX_ExplosiveCoverKnowledge ExplosionSnapshot)
{
    local int Index;

    if (UnitState == none || Path.Length < 2 || Path.Length > 64
        || RemainingTempoCoverChecks < Path.Length - 1)
        return false;
    for (Index = 1; Index < Path.Length; ++Index)
    {
        --RemainingTempoCoverChecks;
        if (class'APX_ExplosiveCoverKnowledge'.static.RiskAtTile(
            UnitState, Path[Index], VisibleEnemies, ExplosionSnapshot) > 0.0)
            return false;
    }
    return true;
}

// Routine travel is never a substitute for combat risk/opportunity scoring.
// Preserve one action while pursuing a remote enemy, except during evacuation.
static function bool CanUseRoutineRoute(bool bImmediateThreats,
    bool bEvacuating, int StandardAP)
{
    return !bImmediateThreats && (bEvacuating || StandardAP >= 2);
}

// Ordinary move utility and the necessary-return floor use the same units.
// A memory fallback is scored AFTER every soft cost; the floor prevents
// memory alone from converting the only legal return into StatusNoPlan.
static function float ScoreOrdinaryRouteCandidate(float PositionGain,
    optional bool bNecessaryMemoryReturn)
{
    local float Value;

    Value = 20.0 + FMin(60.0, PositionGain);
    if (bNecessaryMemoryReturn)
        return FMax(8.0, Value);
    return Value;
}

// A protected hostile still makes movement dangerous even when it was not
// selected as a combat goal. Keep evacuation's existing movement exception.
static function bool RequiresCombatMovement(bool bCombatGoal,
    bool bImmediateThreats, bool bEvacuating)
{
    return bCombatGoal || (bImmediateThreats && !bEvacuating);
}

// A deadline is not permission for every planner to revisit old endpoints.
// Only this actual mission-travel proposal or a validated evac goal opts in.
static function bool EmergencyRouteRevisitAllowed(bool bEvacGoal,
    bool bActiveDeadline, bool bCombatMovement, bool bCombatGoal)
{
    return bEvacGoal || (bActiveDeadline && !bCombatMovement && !bCombatGoal);
}

/** Retain only a first-blue path that hit AssessRoute's zero-work tile
 * preflight. A depleted shared pair/LOS pool cannot be recovered by returning
 * unused local tiles. No other Unknown reason becomes a retry candidate.
 */
static function bool CanRetainBudgetPreparation(bool bCollect, bool bSingleBlue,
    bool bPriority, int PathLength, int ContactStatus, string ContactReason,
    int RemainingTiles, int RemainingPairs, int RemainingLOS)
{
    return bCollect && bSingleBlue && bPriority && PathLength > 1 && PathLength <= 64
        && ContactStatus < 0 && ContactReason == "decision_budget"
        && RemainingTiles < PathLength - 1 && RemainingPairs > 0 && RemainingLOS > 0;
}

/** Observe only the first actual decision-budget preflight skip on a first-blue path. */
private static function bool ShouldObserveBudgetPreparation(string Previous,
    bool bSingleBlue, int ContactStatus, string ContactReason)
{
    return Previous == "" && bSingleBlue && ContactStatus < 0 && ContactReason == "decision_budget";
}

/** Describe the first capture gate, with score rejection possible only after eligibility. */
private static function name BudgetPreparationCaptureOutcome(bool bSlotTaken, bool bRiskRejected,
    bool bCollect, bool bEligible, bool bRetained)
{
    if (bSlotTaken)
        return 'slot_taken';
    if (bRiskRejected)
        return 'risk_rejected';
    if (!bCollect)
        return 'collection_disabled';
    if (!bEligible)
        return 'budget_ineligible';
    if (!bRetained)
        return 'score_rejected';
    return 'retained';
}

/** Format the source, actor, length and capture outcome of a single observed route. */
private static function string DescribeBudgetPreparationCapture(name Source, int UnitID,
    int PathLength, name Outcome)
{
    return "source=" $ Source @ "unit=" $ UnitID @ "steps=" $ (PathLength - 1)
        @ "outcome=" $ Outcome;
}

/** Carry the selected route's source through the existing dispatch evidence.
 * Keep the contact status and reason at the beginning for the preparation gates.
 */
private static function string DescribeRouteSource(string Evidence, name RouteSource)
{
    if (Evidence == "")
        return "route_source=" $ RouteSource;
    return Evidence @ "route_source=" $ RouteSource;
}

/** Finish one retained native path in the same decision using ONLY unspent
 * shared work. The original search already checked hazards, support, endpoint
 * and soft cover/concealment gates. No path search or score adjustment here.
 * Reuse the complete contact snapshot and the normal full-blue safety gates;
 * no proof (including exhausted budget) is never permission to prepare.
 * RetryStage reports the first failed gate, or Clear after all checks pass.
 */
static function bool TryFinishBudgetPreparation(XComGameState_Unit UnitState,
    const out array<TTile> Path, const out array<StateObjectReference> ContactUnits,
    const out array<StateObjectReference> ContactInteractives, bool bSnapshotComplete,
    string SnapshotReason, int HistoryIndex, out int RemainingContactDetectors,
    out int RemainingContactTiles, out int RemainingContactLOS, out int RemainingTempoCoverChecks,
    out string Evidence, out string RetryStage,
    optional APX_ExplosiveCoverKnowledge ExplosionSnapshot)
{
    local array<StateObjectReference> VisibleEnemies;
    local array<float> MeleeThreatReaches, ThreatWeights;
    local float CurrentRisk;
    local int ContactStatus;
    local string ContactReason;

    Evidence = "";
    RetryStage = "invalid_context";
    if (UnitState == none || !bSnapshotComplete || `XCOMHISTORY == none
        || `XCOMHISTORY.GetCurrentHistoryIndex() != HistoryIndex
        || Path.Length < 2 || Path.Length > 64 || Path[0] != UnitState.TileLocation)
        return false;
    RetryStage = "budget";
    if (RemainingContactTiles < Path.Length - 1 || RemainingContactLOS <= 0
        || RemainingTempoCoverChecks < Path.Length - 1
        || !class'APX_ContactEnvelope'.static.HasRoutinePairBudget(Path.Length - 1,
            ContactUnits.Length + ContactInteractives.Length, RemainingContactDetectors))
        return false;
    RetryStage = "contact_rejected";
    ContactStatus = class'APX_ContactEnvelope'.static.AssessRoute(
        UnitState, Path, ContactUnits, ContactInteractives, bSnapshotComplete,
        SnapshotReason, 0, RemainingContactDetectors, RemainingContactTiles, RemainingContactLOS, ContactReason, true);
    if (ContactStatus != 0)
        return false;
    // The full-intel snapshot contains the same known-enemy source as FindGoal.
    // Filter it for this soldier; do not enumerate another global roster.
    VisibleEnemies = ContactUnits;
    FilterLiveThreats(UnitState, VisibleEnemies);
    GetMeleeThreatReaches(UnitState, VisibleEnemies, MeleeThreatReaches);
    GetThreatWeights(UnitState, VisibleEnemies, ThreatWeights);
    CurrentRisk = ExposureRisk(UnitState, UnitState.TileLocation,
        VisibleEnemies, MeleeThreatReaches, ThreatWeights);
    RetryStage = "exposure_rejected";
    if (!BlueRouteExposureSafe(UnitState, Path, VisibleEnemies, MeleeThreatReaches,
        ThreatWeights, CurrentRisk))
        return false;
    RetryStage = "explosive_rejected";
    if (!BlueRouteExplosiveSafe(UnitState, Path, VisibleEnemies, RemainingTempoCoverChecks, ExplosionSnapshot))
        return false;
    RetryStage = "history_changed";
    if (`XCOMHISTORY.GetCurrentHistoryIndex() != HistoryIndex)
        return false;
    Evidence = class'APX_ContactEnvelope'.static.DescribeRouteContact(
        ContactStatus, ContactReason, RemainingContactDetectors, RemainingContactTiles, RemainingContactLOS);
    Evidence = DescribeRouteSource(Evidence, 'budget_preparation');
    RetryStage = "clear";
    return true;
}

/** Build the full native route to one already ranked endpoint. Keep support,
 * terrain, knowledge and concealment checks before the shared contact retry. Gate identifies the failure.
 */
static function bool BuildShortPreparationPath(XComGameState_Unit UnitState,
    TTile Destination, int MaxSteps,
    out int RemainingConcealment, out array<TTile> Path, out string Gate)
{
    local XGUnit Visualizer;
    local float StartSupport;
    local int Step;
    local string ConcealmentReason;

    Path.Length = 0;
    Gate = "path_native";
    Visualizer = XGUnit(UnitState.GetVisualizer());
    if (Visualizer == none || Visualizer.m_kReachableTilesCache == none || MaxSteps <= 0)
        return false;
    StartSupport = NearestSupportDistance(UnitState, UnitState.TileLocation);
    if (!Visualizer.m_kReachableTilesCache.BuildPathToTile(Destination, Path) || Path.Length < 2)
        return false;
    if (Path.Length - 1 > MaxSteps)
    {
        Gate = "path_limit";
        return false;
    }
    if (Path[0] != UnitState.TileLocation || Path[Path.Length - 1] != Destination)
        return false;
    Gate = "path_traversal";
    for (Step = 1; Step < Path.Length; ++Step)
    {
        if (!IsKnownCombatTile(Path[Step])
            || !class'APX_FullIntel'.static.CanPlanAtTile(UnitState, Path[Step])
            || class'APX_HazardKnowledge'.static.HasBlockingHazard(UnitState, Path[Step])
            || !IsSupportedAdvanceStep(StartSupport, NearestSupportDistance(UnitState, Path[Step])))
            return false;
    }
    if (class'APX_ConcealmentPlanner'.static.InspectPathRisk(
        UnitState, Path, ConcealmentReason, RemainingConcealment))
    {
        Gate = "path_concealment_" $ ConcealmentReason;
        return false;
    }
    return true;
}

/** Break exact reduction and gain ties identically for any order of sampled tiles. */
private static function bool EarlierShortTile(TTile Candidate, TTile Incumbent)
{
    if (Candidate.X != Incumbent.X)
        return Candidate.X < Incumbent.X;
    if (Candidate.Y != Incumbent.Y)
        return Candidate.Y < Incumbent.Y;
    return Candidate.Z < Incumbent.Z;
}

/** Return the index of a useful split by pair reduction, local gain and
 * tile coordinates in that order. Read one mover's context without
 * building a path or charging a contact retry. INDEX_NONE leaves no proposal.
 */
static function int RankShortPreparationTile(XComGameState_Unit UnitState,
    const out array<TTile> Destinations, const out array<int> Reductions,
    APX_RouteTempo RouteTempo, int CurrentTurn, out float BestGain, out TTile GoalTile,
    APX_ExplosiveCoverKnowledge ExplosionSnapshot, out string Gate)
{
    local XGUnit Visualizer;
    local MissionGoal Goal;
    local array<StateObjectReference> Enemies;
    local array<float> Reaches, Weights;
    local array<TTile> ReadyExplosionBounds;
    local TTile Tile;
    local float CurrentPosition, StartSupport, StartRisk, Cost, Gain, MinimumGain;
    local int Index, BestIndex;

    Gate = "route_context_rejected";
    Visualizer = XGUnit(UnitState.GetVisualizer());
    if (Visualizer == none || Visualizer.m_kReachableTilesCache == none
        || Destinations.Length < 1 || Destinations.Length > 48
        || Reductions.Length != Destinations.Length || ShouldEvacuate(UnitState)
        || !FindGoal(UnitState, Goal, Enemies) || Goal.bCombat || Goal.bImmediateThreats
        || Goal.bBerserkerSabotageGoal)
        return INDEX_NONE;
    GetMeleeThreatReaches(UnitState, Enemies, Reaches);
    GetThreatWeights(UnitState, Enemies, Weights);
    class'APX_ExplosiveCoverKnowledge'.static.ReadDecisionExplosionBounds(
        UnitState, ReadyExplosionBounds, ExplosionSnapshot);
    StartSupport = NearestSupportDistance(UnitState, UnitState.TileLocation);
    CurrentPosition = PositionScore(UnitState, UnitState.TileLocation, Goal.Tile,
        false, Enemies, Reaches, Weights);
    StartRisk = ExposureRisk(UnitState, UnitState.TileLocation, Enemies, Reaches, Weights);
    BestIndex = INDEX_NONE;
    MinimumGain = FMax(1.0, default.MinimumPositionGain);
    Gate = "endpoint_cost";
    for (Index = 0; Index < Destinations.Length; ++Index)
    {
        Tile = Destinations[Index];
        Cost = Visualizer.m_kReachableTilesCache.GetPathCostToTile(Tile);
        if (Cost < 0.0 || Cost > Visualizer.GetMobility() || Tile == UnitState.TileLocation)
            continue;
        if (Gate == "endpoint_cost")
            Gate = "endpoint_visibility";
        if (!IsKnownCombatTile(Tile) || !class'APX_FullIntel'.static.CanPlanAtTile(UnitState, Tile))
            continue;
        if (Gate == "endpoint_visibility")
            Gate = "endpoint_safety";
        if (class'APX_HazardKnowledge'.static.HasBlockingHazard(UnitState, Tile)
            || class'APX_ExplosiveCoverKnowledge'.static.IsInReadyExplosionBounds(Tile, ReadyExplosionBounds)
            || !IsRoutineBlueExposureAllowed(StartRisk, ExposureRisk(UnitState, Tile, Enemies, Reaches, Weights))
            || !IsSupportedAdvanceDestination(StartSupport, NearestSupportDistance(UnitState, Tile)))
            continue;
        Gate = "endpoint_rank";
        Gain = PositionScore(UnitState, Tile, Goal.Tile, false, Enemies, Reaches, Weights)
            - CurrentPosition - Cost * 0.25;
        if (RouteTempo != none)
            Gain -= RouteTempo.PenaltyFor(UnitState.ObjectID, Goal.Tile, Tile, CurrentTurn);
        if (Gain <= MinimumGain || Reductions[Index] <= 0)
            continue;
        if (BestIndex == INDEX_NONE || Reductions[Index] > Reductions[BestIndex]
            || (Reductions[Index] == Reductions[BestIndex] && (Gain > BestGain
                || (Gain == BestGain && EarlierShortTile(Tile, Destinations[BestIndex])))))
        {
            BestGain = Gain;
            BestIndex = Index;
        }
    }
    if (BestIndex != INDEX_NONE)
        GoalTile = Goal.Tile;
    return BestIndex;
}

/** Test the exact native tile against this unit's current hard visit veto.
 * No soft-memory or other-unit entries are consulted. Nonroutine and emergency
 * proposals keep their original final controller policy.
 */
private static function bool RoutineEndpointBlocked(TTile Destination,
    const out array<TTile> BlockedEndpoints, bool bPriority, int EmergencyRoute)
{
    local TTile Blocked;

    if (!bPriority || EmergencyRoute > 0)
        return false;
    foreach BlockedEndpoints(Blocked)
    {
        if (Blocked == Destination)
            return true;
    }
    return false;
}

/**
 * An endpoint already retained in this decision's bounded local sample list
 * needs no second path or contact assessment. Compare the exact native tile
 * (including height); retain the first sample, including the injected closest
 * tile. This is not a visited-position veto or a cache across decisions.
 */
private static function bool HasRoutineLocalDestination(
    const out array<LocalRouteCandidate> Candidates, TTile Destination)
{
    local LocalRouteCandidate Candidate;

    foreach Candidates(Candidate)
    {
        if (Candidate.Destination == Destination)
            return true;
    }
    return false;
}

/**
 * Give up to eight strongest endpoint samples first access to the existing
 * route checks. Stable ties and original order of the remaining samples
 * preserve all fallback opportunities. No extra path or geometry query.
 * The pre-contact value is an optimistic ordering, not a legality certificate.
 */
private static function PrioritizeRoutineLocalCandidates(out array<LocalRouteCandidate> Candidates)
{
    local int Rank, Index, BestIndex, PriorityCount;
    local LocalRouteCandidate BestCandidate;

    PriorityCount = Min(8, Candidates.Length);
    for (Rank = 0; Rank < PriorityCount; ++Rank)
    {
        BestIndex = Rank;
        for (Index = Rank + 1; Index < Candidates.Length; ++Index)
        {
            if (Candidates[Index].PositionValue > Candidates[BestIndex].PositionValue)
                BestIndex = Index;
        }
        if (BestIndex != Rank)
        {
            BestCandidate = Candidates[BestIndex];
            Candidates.Remove(BestIndex, 1);
            Candidates.InsertItem(Rank, BestCandidate);
        }
    }
}

/**
 * The map marker is not a native interaction anchor when the mission's sole
 * required objective is an unfinished Sweep. Read the actual mission state,
 * not the map name or an inferred number of remaining enemies. Mixed
 * objectives (even completed ones), aborted and unavailable missions are
 * intentionally outside this conservative recovery policy.
 */
static function bool HasSolePendingSweep(XComGameState_BattleData BattleData)
{
    return BattleData != none && !BattleData.bMissionAborted
        && BattleData.MapData.ActiveMission.MissionObjectives.Length == 1
        && BattleData.MapData.ActiveMission.MissionObjectives[0].ObjectiveName == 'Sweep'
        && BattleData.MapData.ActiveMission.MissionObjectives[0].bIsTacticalObjective
        && BattleData.MapData.ActiveMission.MissionObjectives[0].bIsStrategyObjective
        && !BattleData.MapData.ActiveMission.MissionObjectives[0].bCompleted;
}

/** Recovery is an ordinary first blue only, after the marker's entire existing
 * search failed. The caller's first-blue gate already reserves an AP and
 * excludes a ready objective interaction, urgent threats and poison escape.
 */
static function bool CanTryMapSweepFallback(string GoalSource, bool bPriority,
    bool bSingleBlue, int PathLength, int DeferredLength)
{
    return GoalSource == "map_objective" && bPriority && bSingleBlue
        && PathLength < 2 && DeferredLength < 2;
}

/** Select one current, authorized hostile goal from the bounded enemy list.
 * Omit a reclaimable controlled squadmate and, on retry, the one tried tile.
 * When RequiredGoal has one tile, also require an eligible enemy on
 * that exact tile. Destination still reports this soldier's preferred
 * goal. Neither the ranking nor confirmation consumes a path query.
 */
private static function bool SelectMapSweepFallbackGoal(XComGameState_Unit UnitState,
    const out array<StateObjectReference> Enemies, out TTile Destination,
    optional const out array<TTile> ExcludedSweepGoal, optional const out array<TTile> RequiredGoal)
{
    local XComGameState_Unit Enemy;
    local StateObjectReference Ref;
    local MissionGoal AlternativeGoal;
    local bool bConfirmed;

    if (UnitState == none || `XCOMHISTORY == none || Enemies.Length < 1 || Enemies.Length > 64
        || RequiredGoal.Length > 1)
        return false;
    bConfirmed = RequiredGoal.Length == 0;
    foreach Enemies(Ref)
    {
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
        if (Enemy == none || !Enemy.IsAlive() || Enemy.IsIncapacitated()
            || Enemy.bRemovedFromPlay || Enemy.IsCivilian()
            || Enemy.GetMyTemplate() == none || Enemy.GetMyTemplate().bIsCosmetic
            || !UnitState.IsEnemyUnit(Enemy) || Enemy.GetMyTemplateName() == 'HostileVIPCivilian'
            || (ExcludedSweepGoal.Length == 1 && Enemy.TileLocation == ExcludedSweepGoal[0])
            || class'APX_CombatPlanner'.static.IsReclaimableControlledSquadmate(UnitState, Enemy)
            || !class'APX_FullIntel'.static.CanPlanAtTile(UnitState, Enemy.TileLocation))
            continue;
        if (!bConfirmed && Enemy.TileLocation == RequiredGoal[0])
            bConfirmed = true;
        ConsiderGoal(UnitState, Enemy.TileLocation, 40.0, true, AlternativeGoal);
    }
    if (!bConfirmed || !AlternativeGoal.bFound)
        return false;
    Destination = AlternativeGoal.Tile;
    return true;
}

/**
 * One alternative A* query, at most 63 prefix endpoints, and one native
 * reachable-cache path build. Choose the closest strictly progressing blue
 * endpoint on that prefix; never scan all reachable tiles again. This is a
 * bounded proposal, not proof that no other route to Sweep exists.
 * QueryDiagnostic preserves the original A* result independently of later
 * endpoint/cache/safety failures. No retry or neighboring-goal search.
 */
private static function bool BuildMapSweepFallbackPath(XComGameState_Unit UnitState,
    XGUnit UnitVisualizer, TTile GoalTile, const out array<TTile> BlockedEndpoints,
    float StartSupport, out array<TTile> Path, out string Reason, out string QueryDiagnostic,
    optional const out array<TTile> ReadyExplosionBounds)
{
    local array<TTile> FullPath;
    local TTile Destination, CandidateTile;
    local int Index;
    local float StartDistance, Distance, BestDistance, Cost;
    local bool bFound;

    Path.Length = 0;
    QueryDiagnostic = "sweep_goal_x=" $ GoalTile.X @ "sweep_goal_y=" $ GoalTile.Y
        @ "sweep_goal_z=" $ GoalTile.Z;
    Reason = "sweep_native_path_unavailable";
    if (!class'X2PathSolver'.static.BuildPath(UnitState,
        UnitState.TileLocation, GoalTile, FullPath, false))
    {
        QueryDiagnostic = QueryDiagnostic @ "sweep_query=failed";
        return false;
    }
    if (FullPath.Length < 2)
    {
        Reason = "sweep_native_path_invalid_result";
        QueryDiagnostic = QueryDiagnostic @ "sweep_query=too_short" @ "sweep_path_length=" $ FullPath.Length;
        return false;
    }
    if (FullPath[0] != UnitState.TileLocation)
    {
        Reason = "sweep_native_path_invalid_result";
        QueryDiagnostic = QueryDiagnostic @ "sweep_query=wrong_start" @ "sweep_path_length=" $ FullPath.Length;
        return false;
    }
    QueryDiagnostic = QueryDiagnostic @ "sweep_query=valid_start" @ "sweep_path_length=" $ FullPath.Length;

    Reason = "sweep_no_progressing_blue_endpoint";
    StartDistance = TileDistance(UnitState.TileLocation, GoalTile);
    BestDistance = StartDistance;
    for (Index = 1; Index < Min(64, FullPath.Length); ++Index)
    {
        CandidateTile = FullPath[Index];
        Distance = TileDistance(CandidateTile, GoalTile);
        if (StartDistance - Distance < 1.0 || Distance >= BestDistance
            || RoutineEndpointBlocked(CandidateTile, BlockedEndpoints, true, 0)
            || class'APX_ExplosiveCoverKnowledge'.static.IsInReadyExplosionBounds(CandidateTile, ReadyExplosionBounds)
            || !IsKnownCombatTile(CandidateTile)
            || !IsSupportedCombatDestination(UnitState, CandidateTile)
            || !UnitVisualizer.m_kReachableTilesCache.IsTileReachable(CandidateTile)
            || !IsSupportedAdvanceDestination(StartSupport,
                NearestSupportDistance(UnitState, CandidateTile)))
            continue;
        Cost = UnitVisualizer.m_kReachableTilesCache.GetPathCostToTile(CandidateTile);
        if (Cost < 0.0 || Cost > UnitVisualizer.GetMobility())
            continue;
        BestDistance = Distance;
        Destination = CandidateTile;
        bFound = true;
    }
    if (!bFound)
        return false;

    Reason = "sweep_native_blue_path_rejected";
    if (!UnitVisualizer.m_kReachableTilesCache.BuildPathToTile(Destination, Path)
        || Path.Length < 2 || Path.Length > 64
        || Path[0] != UnitState.TileLocation || Path[Path.Length - 1] != Destination)
    {
        Path.Length = 0;
        return false;
    }
    // Check the actual cache path rather than trusting the long A* prefix.
    Reason = "sweep_unsafe_step";
    for (Index = 1; Index < Path.Length; ++Index)
    {
        if (!IsKnownCombatTile(Path[Index])
            || !class'APX_FullIntel'.static.CanPlanAtTile(UnitState, Path[Index])
            || class'APX_HazardKnowledge'.static.HasBlockingHazard(UnitState, Path[Index])
            || !IsSupportedAdvanceStep(StartSupport,
                NearestSupportDistance(UnitState, Path[Index])))
        {
            Path.Length = 0;
            return false;
        }
    }
    Reason = "sweep_blue_path_ready";
    return true;
}

/**
 * Try one alternate Sweep approach only after ordinary marker planning failed.
 * Use the same current unit, threat snapshot and remaining shared allowances.
 * A clear current route is necessary, not a guarantee of future safety.
 * Outputs are published only on success; no second-blue ticket is awarded.
 * The original marker remains the route-memory key. The actual pursuit goal
 * is recorded independently so a temporary recovery cannot reset that memory.
 * QueryDiagnostic preserves the native query result after later qualification.
 * AttemptedSweepGoal contains one tile only if the native query was reached.
 */
private static function bool TryMapSweepFallback(XComGameState_Unit UnitState,
    XGUnit UnitVisualizer, const out array<StateObjectReference> VisibleEnemies,
    const out array<float> MeleeThreatReaches, const out array<float> ThreatWeights,
    const out array<StateObjectReference> ContactUnits,
    const out array<StateObjectReference> ContactInteractives,
    const out array<TTile> BlockedEndpoints, bool bContactSnapshotComplete,
    string ContactSnapshotReason, APX_RouteTempo RouteTempo, int CurrentTurn,
    out int RemainingContactDetectors, out int RemainingContactTiles,
    out int RemainingContactLOS, out int RemainingTempoCoverChecks,
    out int RemainingConcealmentChecks, out array<TTile> Path,
    out float Score, TTile SelectedRouteGoal, out string Evidence, out string Reason,
    out string QueryDiagnostic, optional const out array<TTile> ReadyExplosionBounds,
    optional out array<TTile> AttemptedSweepGoal, optional const out array<TTile> ExcludedSweepGoal,
    optional APX_ExplosiveCoverKnowledge ExplosionSnapshot)
{
    local XComGameState_BattleData BattleData;
    local TTile AlternativeGoal, Destination;
    local array<TTile> CandidatePath;
    local float StartSupport, StartRisk, Gain, MemoryPenalty, PathCost;
    local int ContactStatus;
    local string ContactReason, ConcealmentReason;

    AttemptedSweepGoal.Length = 0;
    QueryDiagnostic = "sweep_query=not_checked";
    Reason = "sweep_context_unavailable";
    if (UnitState == none || UnitVisualizer == none || UnitVisualizer.m_kReachableTilesCache == none
        || `XCOMHISTORY == none || `XWORLD == none || !bContactSnapshotComplete)
        return false;
    Reason = "sweep_not_sole_pending_objective";
    BattleData = XComGameState_BattleData(`XCOMHISTORY.GetSingleGameStateObjectForClass(
        class'XComGameState_BattleData', true));
    if (!HasSolePendingSweep(BattleData))
        return false;
    Reason = "sweep_no_authorized_enemy";
    if (!SelectMapSweepFallbackGoal(UnitState, VisibleEnemies, AlternativeGoal, ExcludedSweepGoal))
        return false;
    if (ExcludedSweepGoal.Length == 1)
        QueryDiagnostic = QueryDiagnostic @ "sweep_goal_x=" $ AlternativeGoal.X
            @ "sweep_goal_y=" $ AlternativeGoal.Y @ "sweep_goal_z=" $ AlternativeGoal.Z;
    // Do not start another path query with already exhausted shared work.
    Reason = "sweep_inspection_budget";
    if (RemainingContactTiles <= 0 || RemainingContactDetectors <= 0
        || RemainingContactLOS <= 0 || RemainingTempoCoverChecks <= 0
        || (UnitState.IsConcealed() && RemainingConcealmentChecks <= 0))
        return false;
    StartSupport = NearestSupportDistance(UnitState, UnitState.TileLocation);
    AttemptedSweepGoal.AddItem(AlternativeGoal);
    if (!BuildMapSweepFallbackPath(UnitState, UnitVisualizer, AlternativeGoal,
        BlockedEndpoints, StartSupport, CandidatePath, Reason, QueryDiagnostic, ReadyExplosionBounds))
        return false;
    Destination = CandidatePath[CandidatePath.Length - 1];
    if (ExcludedSweepGoal.Length == 1)
        QueryDiagnostic = QueryDiagnostic @ "sweep_blue_length=" $ CandidatePath.Length
            @ "sweep_blue_end_x=" $ Destination.X @ "sweep_blue_end_y=" $ Destination.Y
            @ "sweep_blue_end_z=" $ Destination.Z;
    Reason = "sweep_native_blue_cost_changed";
    PathCost = UnitVisualizer.m_kReachableTilesCache.GetPathCostToTile(Destination);
    if (PathCost < 0.0 || PathCost > UnitVisualizer.GetMobility())
        return false;
    // Match the ordinary local position gain, travel cost and memory policy,
    // with an additional full-blue exposure requirement for this recovery.
    Gain = PositionScore(UnitState, Destination, AlternativeGoal, false,
        VisibleEnemies, MeleeThreatReaches, ThreatWeights)
        - PositionScore(UnitState, UnitState.TileLocation, AlternativeGoal, false,
            VisibleEnemies, MeleeThreatReaches, ThreatWeights)
        - PathCost * 0.25;
    MemoryPenalty = 0.0;
    if (RouteTempo != none)
        MemoryPenalty = RouteTempo.PenaltyFor(UnitState.ObjectID, SelectedRouteGoal, Destination, CurrentTurn);
    Gain -= MemoryPenalty;
    Reason = "sweep_gain_risk_rejected";
    if (Gain < FMax(1.0, default.MinimumPositionGain))
        return false;
    StartRisk = ExposureRisk(UnitState, UnitState.TileLocation, VisibleEnemies,
        MeleeThreatReaches, ThreatWeights);
    Reason = "sweep_exposure_rejected";
    if (!BlueRouteExposureSafe(UnitState, CandidatePath, VisibleEnemies,
        MeleeThreatReaches, ThreatWeights, StartRisk))
        return false;
    ContactStatus = class'APX_ContactEnvelope'.static.AssessRoute(
        UnitState, CandidatePath, ContactUnits, ContactInteractives,
        bContactSnapshotComplete, ContactSnapshotReason, 0,
        RemainingContactDetectors, RemainingContactTiles, RemainingContactLOS, ContactReason, true);
    if (ContactStatus != 0)
    {
        Reason = "sweep_contact_rejected_" $ ContactStatus $ "_" $ ContactReason;
        return false;
    }
    Reason = "sweep_explosive_or_cover_budget";
    if (!BlueRouteExplosiveSafe(UnitState, CandidatePath, VisibleEnemies, RemainingTempoCoverChecks, ExplosionSnapshot))
        return false;
    if (class'APX_ConcealmentPlanner'.static.InspectPathRisk(UnitState, CandidatePath,
        ConcealmentReason, RemainingConcealmentChecks))
    {
        Reason = "sweep_concealment_rejected_" $ ConcealmentReason;
        return false;
    }
    Path = CandidatePath;
    Score = ScoreOrdinaryRouteCandidate(Gain);
    Evidence = class'APX_ContactEnvelope'.static.DescribeRouteContact(
        ContactStatus, ContactReason, RemainingContactDetectors, RemainingContactTiles, RemainingContactLOS)
        @ "goal_source=map_objective_sweep_fallback"
        @ "goal_x=" $ AlternativeGoal.X @ "goal_y=" $ AlternativeGoal.Y @ "goal_z=" $ AlternativeGoal.Z
        @ "memory_goal_x=" $ SelectedRouteGoal.X @ "memory_goal_y=" $ SelectedRouteGoal.Y
        @ "memory_goal_z=" $ SelectedRouteGoal.Z;
    Reason = "sweep_clear_progress";
    return true;
}

/** Progress in tiles toward the closest of the two actually attempted goals.
 * A move toward the distant goal cannot hide regression from both goals.
 */
private static function float SweepLocalProgress(float StartFirst, float StartSecond,
    float EndFirst, float EndSecond)
{
    return FMin(StartFirst, StartSecond) - FMin(EndFirst, EndSecond);
}

/** Ordinary position gain with travel cost and the original marker's memory.
 * Progress is in tiles; risk and support use the existing position units.
 */
private static function float SweepLocalGain(float Progress, float StartRisk, float EndRisk,
    float StartSquad, float EndSquad, float Cost, float MemoryPenalty)
{
    return 3.0 * Progress - (EndRisk - StartRisk) + EndSquad - StartSquad
        - 0.25 * Cost - MemoryPenalty;
}

/** A supplied, current delayed-threat snapshot must certify the tile clear.
 * None means no active snapshot from the controller, not proof of no hazards;
 * the independent native tile, poison and explosive-cover gates still apply.
 * Count only positive, covered danger separately from incomplete observations.
 */
private static function bool IsSweepLocalDelayedSafe(APX_HazardKnowledge Hazards, TTile Tile,
    optional out int UnsafeCount)
{
    local float Damage, Risk;
    local int Centers, Coverage;

    if (Hazards == none)
        return true;
    Risk = Hazards.ReadDelayedRisk(Tile, Damage, Centers, Coverage);
    if (Risk > 0.0 && Coverage > 0)
        ++UnsafeCount;
    return Risk == 0.0 && Coverage > 0;
}

/** Give up a duplicate or non-progressing slot first, otherwise the
 * weakest longer approach. Protect each full-tile advancing coordinate
 * within ShortLimit tiles, including the original sample. Return INDEX_NONE
 * if all slots are protected. bSpareOnly preserves all progress over half a tile.
 */
private static function int SweepReplacementSlot(const out array<TTile> Samples,
    TTile Origin, TTile FirstGoal, TTile SecondGoal, float ShortLimit, optional bool bSpareOnly)
{
    local int Index, Slot;
    local array<TTile> Seen;
    local float StartFirst, StartSecond, Progress, Distance, Estimate, Lowest;

    StartFirst = TileDistance(Origin, FirstGoal);
    StartSecond = TileDistance(Origin, SecondGoal);
    Slot = INDEX_NONE;
    for (Index = 0; Index < Samples.Length; ++Index)
    {
        if (class'APX_PlantInteractionKnowledge'.static.ContainsTile(Seen, Samples[Index]))
            return Index;
        Seen.AddItem(Samples[Index]);
        Progress = SweepLocalProgress(StartFirst, StartSecond,
            TileDistance(Samples[Index], FirstGoal), TileDistance(Samples[Index], SecondGoal));
        // Fractional approaches can replace only a duplicate or a slot
        // with no useful progress. Never evict a v126 route for one.
        if (Progress <= 0.5 || (!bSpareOnly && Progress < 1.0))
            return Index;
        if (bSpareOnly)
            continue;
        Distance = TileDistance(Origin, Samples[Index]);
        if (Distance <= ShortLimit)
            continue;
        Estimate = Progress - 0.25 * Distance;
        if (Slot == INDEX_NONE || Estimate < Lowest)
        {
            Lowest = Estimate;
            Slot = Index;
        }
    }
    return Slot;
}

/** Keep the first two approaches in their original order. Only the
 * fractional pass may fill a third slot, using a duplicate or a tile
 * with at most half a tile of progress. Both passes share the same cap
 * of one quarter of this soldier's sample.
 */
private static function AddSweepApproaches(out array<LocalRouteCandidate> Nearby,
    TTile Origin, TTile FirstGoal, TTile SecondGoal, float ShortLimit,
    out array<TTile> Samples, out SweepShortTrace ShortCheck, bool bSpareOnly)
{
    local int Rank, Slot, SlotsLeft, InsertLimit;

    InsertLimit = 2;
    if (bSpareOnly)
        InsertLimit = 3;
    SlotsLeft = Min(InsertLimit, Samples.Length / 4) - ShortCheck.Tiles.Length;
    if (SlotsLeft <= 0 || Nearby.Length == 0)
        return;
    PrioritizeRoutineLocalCandidates(Nearby);
    for (Rank = 0; Rank < Min(Nearby.Length, SlotsLeft); ++Rank)
    {
        Slot = SweepReplacementSlot(Samples, Origin, FirstGoal, SecondGoal, ShortLimit, bSpareOnly);
        if (Slot == INDEX_NONE)
        {
            if (ShortCheck.Tiles.Length == 0 && !bSpareOnly)
                ShortCheck.Outcome = "already_short";
            break;
        }
        Samples[Slot] = Nearby[Rank].Destination;
        ShortCheck.Tiles.AddItem(Nearby[Rank].Destination);
        ShortCheck.Outcome = "endpoint_rejected";
    }
}

/** Look between the ordinary sample indices using only previously returned
 * coordinates. Inspect up to 240 tiles and read at most 24 cached costs.
 * Prefer an affordable endpoint over a geometrically close detour.
 * Use at most two full-tile approaches and three insertions in total.
 */
private static function IncludeShortSweepTiles(const out array<TTile> Tiles, TTile Origin,
    TTile FirstGoal, TTile SecondGoal, float ShortLimit, out array<TTile> Samples,
    out SweepShortTrace ShortCheck, optional X2ReachableTilesCache Cache)
{
    local array<LocalRouteCandidate> Nearby, Diagonal;
    local int CostChecks;
    local float CachedCost;
    local LocalRouteCandidate Candidate;
    local TTile Tile;
    local int Count, Gap, LeftIndex, RightIndex, Width, Offset;
    local float StartFirst, StartSecond, Distance, Progress;

    CostChecks = 24;
    ShortCheck.Tiles.Length = 0;
    ShortCheck.Outcome = "not_needed";
    Count = Samples.Length;
    if (Count < 4 || Count > 48 || Count >= Tiles.Length)
        return;
    ShortCheck.Outcome = "no_match";
    StartFirst = TileDistance(Origin, FirstGoal);
    StartSecond = TileDistance(Origin, SecondGoal);
    for (Gap = 1; Gap < Count; ++Gap)
    {
        LeftIndex = ((Gap - 1) * (Tiles.Length - 1)) / (Count - 1);
        RightIndex = (Gap * (Tiles.Length - 1)) / (Count - 1);
        // Inspect intervening native coordinates for a short alternative.
        // Only three can enter the existing bounded safety comparison.
        Width = Min(RightIndex - LeftIndex - 1, 240 / (Count - 1));
        for (Offset = 1; Offset <= Width; ++Offset)
        {
            Tile = Tiles[LeftIndex + (Offset * (RightIndex - LeftIndex)) / (Width + 1)];
            Distance = TileDistance(Origin, Tile);
            if (Distance <= 0.0 || Distance > ShortLimit)
                continue;
            Progress = SweepLocalProgress(StartFirst, StartSecond,
                TileDistance(Tile, FirstGoal), TileDistance(Tile, SecondGoal));
            if (Progress <= 0.5 || class'APX_PlantInteractionKnowledge'.static.ContainsTile(Samples, Tile))
                continue;
            Candidate.Destination = Tile;
            Candidate.PositionValue = Progress - 0.25 * Distance;
            if (Cache != none && CostChecks > 0)
            {
                --CostChecks;
                CachedCost = Cache.GetPathCostToTile(Tile);
                if (CachedCost > 0.0 && CachedCost <= ShortLimit)
                    Candidate.PositionValue += 6.0;
            }
            if (Progress >= 1.0)
            {
                if (!HasRoutineLocalDestination(Nearby, Tile))
                    Nearby.AddItem(Candidate);
            }
            else if (!HasRoutineLocalDestination(Diagonal, Tile))
                Diagonal.AddItem(Candidate);
        }
    }
    AddSweepApproaches(Nearby, Origin, FirstGoal, SecondGoal, ShortLimit, Samples, ShortCheck, false);
    AddSweepApproaches(Diagonal, Origin, FirstGoal, SecondGoal, ShortLimit, Samples, ShortCheck, true);
}

/** Only for the quiet Sweep fallback. Keep full risk for actual sight,
 * active or unverified groups. A verified idle patrol still contributes
 * forecast exposure. Every path must separately pass the contact gates.
 */
private static function PriceQuietGroups(XComGameState_Unit Soldier,
    const out array<StateObjectReference> Enemies, out array<float> Weights)
{
    local XComGameState_Unit Enemy;
    local array<StateObjectReference> Immediate;
    local int Index, HistoryIndex;

    if (`XCOMHISTORY == none || Weights.Length != Enemies.Length || Enemies.Length > 64)
        return;
    HistoryIndex = `XCOMHISTORY.GetCurrentHistoryIndex();
    GetImmediateThreats(Soldier, Immediate);
    for (Index = 0; Index < Enemies.Length; ++Index)
    {
        if (Immediate.Find('ObjectID', Enemies[Index].ObjectID) != INDEX_NONE || Weights[Index] <= 0.0)
            continue;
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Enemies[Index].ObjectID));
        if (class'APX_ContactEnvelope'.static.IdleSweepGroup(Enemy, HistoryIndex))
            Weights[Index] = Weights[Index] * 0.5;
    }
}

/** Separate left and right approaches relative to the attempted goal.
 * An elevation change gets its own slot even when it runs parallel to the goal.
 */
private static function int SweepSector(TTile Origin, TTile Goal, TTile Tile)
{
    local float CrossSide;

    if (Tile.Z > Origin.Z)
        return 2;
    if (Tile.Z < Origin.Z)
        return 3;
    CrossSide = float(Goal.X - Origin.X) * float(Tile.Y - Origin.Y)
        - float(Goal.Y - Origin.Y) * float(Tile.X - Origin.X);
    if (CrossSide > 0.0)
        return 0;
    if (CrossSide < 0.0)
        return 1;
    return 4;
}

/** Replace only an origin or a retreat already outside the detour bound.
 * Commit no path here. The normal terrain, support, risk and route gates
 * still run on the replacement and the squad's sample count is unchanged.
 */
private static function void SeedSweepExits(XComGameState_Unit Soldier, X2ReachableTilesCache Cache,
    TTile FirstGoal, TTile SecondGoal, float ShortLimit, const out array<TTile> Tiles,
    out array<TTile> Samples)
{
    local array<int> Slots;
    local array<TTile> Picks;
    local array<float> Values;
    local TTile Origin, Tile;
    local int Index, Count, Sector, CostChecks, NextSlot;
    local float First, Second, Gain, Cost, Value, Support;

    if (Samples.Length < 4 || Tiles.Length <= Samples.Length)
        return;
    Origin = Soldier.TileLocation;
    First = TileDistance(Origin, FirstGoal);
    Second = TileDistance(Origin, SecondGoal);
    for (Index = 0; Index < Samples.Length; ++Index)
    {
        Tile = Samples[Index];
        if (Tile == Origin || SweepLocalProgress(First, Second, TileDistance(Tile, FirstGoal),
            TileDistance(Tile, SecondGoal)) < -0.75)
            Slots.AddItem(Index);
    }
    if (Slots.Length == 0)
        return;
    for (Sector = 0; Sector < 5; ++Sector)
    {
        Picks.AddItem(Origin);
        Values.AddItem(-10000.0);
    }
    Support = NearestSupportDistance(Soldier, Origin);
    Count = Min(192, Tiles.Length);
    CostChecks = 0;
    for (Index = 0; Index < Count; ++Index)
    {
        Tile = Tiles[(Index * (Tiles.Length - 1)) / (Count - 1)];
        if (Tile == Origin || TileDistance(Origin, Tile) > ShortLimit
            || class'APX_PlantInteractionKnowledge'.static.ContainsTile(Samples, Tile))
            continue;
        Gain = SweepLocalProgress(First, Second, TileDistance(Tile, FirstGoal), TileDistance(Tile, SecondGoal));
        if (Gain < -0.75 || !IsKnownCombatTile(Tile))
            continue;
        if (CostChecks >= 32)
            break;
        ++CostChecks;
        Cost = Cache.GetPathCostToTile(Tile);
        if (Cost <= 0.0 || Cost > ShortLimit)
            continue;
        Sector = SweepSector(Origin, FirstGoal, Tile);
        Value = Gain - 0.25 * Cost + AdvanceCoverLevel(Soldier, Tile, FirstGoal)
            + FMin(2.0, Support - NearestSupportDistance(Soldier, Tile));
        if (Value > Values[Sector])
        {
            Picks[Sector] = Tile;
            Values[Sector] = Value;
        }
    }
    NextSlot = 0;
    for (Sector = 0; Sector < 5; ++Sector)
    {
        if (NextSlot >= Slots.Length)
            break;
        if (Picks[Sector] != Origin)
        {
            Samples[Slots[NextSlot]] = Picks[Sector];
            ++NextSlot;
        }
    }
}

/** Append a label only for a newly inserted short tile (zero to three).
 * The order follows the sample, independently of any later path ranking.
 */
private static function NoteShortEndpoint(out SweepEndpointCounts Counts, bool bShort, string Result)
{
    if (!bShort)
        return;
    if (Counts.ShortEnds != "")
        Counts.ShortEnds = Counts.ShortEnds $ ",";
    Counts.ShortEnds = Counts.ShortEnds $ Result;
}

/** Return the first failed safety check in the original short-circuit
 * order. Empty permits a cost lookup, never dispatch or path approval.
 */
private static function string SweepEndpointBlocker(XComGameState_Unit UnitState,
    X2ReachableTilesCache Cache, TTile Tile, float StartSupport,
    const out array<TTile> BlockedEndpoints, const out array<TTile> ReadyExplosionBounds,
    APX_HazardKnowledge Hazards, out SweepEndpointCounts Counts)
{
    if (RoutineEndpointBlocked(Tile, BlockedEndpoints, true, 0))
    {
        ++Counts.Blocked;
        return "block";
    }
    if (!Cache.IsTileReachable(Tile))
    {
        ++Counts.Unreachable;
        return "reach";
    }
    if (!IsKnownCombatTile(Tile))
    {
        ++Counts.UnknownTile;
        return "unknown";
    }
    if (!IsSupportedCombatDestination(UnitState, Tile))
    {
        ++Counts.Unsupported;
        return "support";
    }
    if (!IsSupportedAdvanceDestination(StartSupport, NearestSupportDistance(UnitState, Tile)))
    {
        ++Counts.Separated;
        return "separate";
    }
    if (class'APX_HazardKnowledge'.static.HasBlockingHazard(UnitState, Tile))
    {
        ++Counts.Hazard;
        return "hazard";
    }
    if (class'APX_ExplosiveCoverKnowledge'.static.IsInReadyExplosionBounds(Tile, ReadyExplosionBounds))
    {
        ++Counts.Explosion;
        return "blast";
    }
    if (!IsSweepLocalDelayedSafe(Hazards, Tile, Counts.ConfirmedDelay))
    {
        ++Counts.Delayed;
        return "delay";
    }
    return "";
}

/** Compact counts before path probing. Ranked is the actual list length,
 * not a prediction of how many probes the shared budget will permit.
 */
private static function string DescribeSweepEndpoints(const out SweepEndpointCounts Counts, int Ranked)
{
    local string Detail;

    Detail = "sweep_ranked=" $ Ranked
        @ "sweep_reject=dup:" $ Counts.Repeated $ ",origin:" $ Counts.Origin
        $ ",progress:" $ Counts.LowProgress $ ",block:" $ Counts.Blocked
        $ ",reach:" $ Counts.Unreachable $ ",unknown:" $ Counts.UnknownTile
        $ ",support:" $ Counts.Unsupported $ ",separate:" $ Counts.Separated
        $ ",hazard:" $ Counts.Hazard $ ",blast:" $ Counts.Explosion
        $ ",delay:" $ Counts.Delayed $ ",cost:" $ Counts.BadCost
        $ ",exposure:" $ Counts.Exposed $ ",gain:" $ Counts.LowGain;
    if (Counts.ShortEnds != "")
        Detail = Detail @ "sweep_short_ends=" $ Counts.ShortEnds;
    return Detail;
}

/** Staying has zero movement gain. Require at least one net position
 * point and more than half a tile of progress, a short blue, no extra
 * exposure and no current return penalty. Ordinary routes keep their
 * own threshold and memory policy. Never award a bonus for unused AP.
 */
private static function bool WorthSweepStep(float Progress, float Distance, float Cost,
    float ShortLimit, float StartRisk, float EndRisk, float Gain, float Penalty)
{
    return Progress > 0.5 && Distance > 0.0 && Distance <= ShortLimit
        && Cost > 0.0 && Cost <= ShortLimit && EndRisk <= StartRisk
        && Gain >= 1.0 && Penalty <= 0.0;
}

/** Compare a short detour only after ordinary progress failed.
 * A cache neighbour with an open edge is a hint, never a second movement.
 * Reassess both its safety and its availability on the next decision.
 */
private static function bool OpensSweepEdge(TTile Tile, const out array<TTile> Samples,
    TTile FirstGoal, TTile SecondGoal, float StartFirst, float StartSecond)
{
    local TTile NextTile;

    if (`XWORLD == none)
        return false;
    foreach Samples(NextTile)
    {
        if (NextTile.Z == Tile.Z && TileDistance(Tile, NextTile) <= 1.5
            && SweepLocalProgress(StartFirst, StartSecond, TileDistance(NextTile, FirstGoal),
                TileDistance(NextTile, SecondGoal)) > 0.5
            && !`XWORLD.IsAdjacentTileBlocked(Tile, NextTile))
            return true;
    }
    return false;
}

/** Sample this soldier's share of up to 48 native blue endpoints, rank legal
 * possibilities by the ordinary gain and retain the original marker memory.
 * Cache enumeration is native; only the subsequent endpoint work is capped.
 * No A* query or path build occurs here. All candidates still need validation.
 */
private static function CollectSweepLocalCandidates(XComGameState_Unit UnitState,
    X2ReachableTilesCache Cache, float MaxCost, TTile FirstGoal, TTile SecondGoal, TTile MarkerGoal,
    const out array<TTile> BlockedEndpoints, const out array<TTile> ReadyExplosionBounds,
    const out array<StateObjectReference> Enemies, const out array<float> Reaches,
    const out array<float> Weights, APX_RouteTempo RouteTempo, int CurrentTurn,
    APX_HazardKnowledge Hazards, out array<LocalRouteCandidate> Candidates,
    out int Sampled, out string Reason, int SampleLimit, out SweepShortTrace ShortCheck)
{
    local array<TTile> Tiles;
    local array<TTile> Samples;
    local array<TTile> Checked;
    local LocalRouteCandidate Candidate;
    local TTile Tile;
    local int Count, Sample, Index;
    local float StartFirst, StartSecond, Progress, Cost, StartSupport, StartRisk, StartSquad, Penalty;
    local bool bShort, bDetours;
    local SweepEndpointCounts Counts;
    local string Blocker;

    Candidates.Length = 0;
    Sampled = 0;
    Reason = "sweep_local_no_progress";
    StartFirst = TileDistance(UnitState.TileLocation, FirstGoal);
    StartSecond = TileDistance(UnitState.TileLocation, SecondGoal);
    StartSupport = NearestSupportDistance(UnitState, UnitState.TileLocation);
    StartRisk = ExposureRisk(UnitState, UnitState.TileLocation, Enemies, Reaches, Weights);
    StartSquad = SquadPositionScore(UnitState, UnitState.TileLocation);
    Cache.GetAllPathableTiles(Tiles, MaxCost);
    Count = Min(48, Min(SampleLimit, Tiles.Length));
    for (Sample = 0; Sample < Count; ++Sample)
    {
        Index = (Sample * Max(0, Tiles.Length - 1)) / Max(1, Count - 1);
        Samples.AddItem(Tiles[Index]);
    }
    ShortCheck.Steps.Length = 0;
    ShortCheck.StepOutcome = "";
    ShortCheck.Origin = UnitState.TileLocation;
    ShortCheck.CostLimit = FMin(MaxCost, 4.5);
    IncludeShortSweepTiles(Tiles, UnitState.TileLocation, FirstGoal, SecondGoal, ShortCheck.CostLimit, Samples, ShortCheck, Cache);
    // A spread squad may also take a short lateral step toward help.
    // Hold it behind ordinary advances and require an actual open edge.
    bDetours = RouteTempo != none;
    if (bDetours)
        SeedSweepExits(UnitState, Cache, FirstGoal, SecondGoal, ShortCheck.CostLimit, Tiles, Samples);
    ShortCheck.bIncomplete = false;
    foreach Samples(Tile)
    {
        ++Sampled;
        if (class'APX_PlantInteractionKnowledge'.static.ContainsTile(Checked, Tile))
        {
            ++Counts.Repeated;
            continue;
        }
        Checked.AddItem(Tile);
        Progress = SweepLocalProgress(StartFirst, StartSecond,
            TileDistance(Tile, FirstGoal), TileDistance(Tile, SecondGoal));
        // A short lateral detour needs stronger proof below.
        if (Tile == UnitState.TileLocation)
        {
            ++Counts.Origin;
            continue;
        }
        if (Progress <= 0.5 && (!bDetours || Progress < -0.75))
        {
            ++Counts.LowProgress;
            continue;
        }
        Reason = "sweep_local_no_safe_endpoint";
        Blocker = SweepEndpointBlocker(UnitState, Cache, Tile, StartSupport,
            BlockedEndpoints, ReadyExplosionBounds, Hazards, Counts);
        bShort = class'APX_PlantInteractionKnowledge'.static.ContainsTile(ShortCheck.Tiles, Tile);
        if (Blocker != "")
        {
            NoteShortEndpoint(Counts, bShort, Blocker);
            continue;
        }
        Cost = Cache.GetPathCostToTile(Tile);
        // A geometrically close endpoint may need a detour. It can still
        // compete as an ordinary blue route, never as a low-gain short step.
        if (Cost <= 0.0 || Cost > MaxCost || (bShort && Cost > ShortCheck.CostLimit
            && !class'APX_LastSoldier'.static.IsAlone(UnitState)))
        {
            // A valid but long detour is a known rejection. It must not
            // erase independent evidence that another endpoint is dangerous.
            if (!(Cost > 0.0 && Cost <= MaxCost))
                ShortCheck.bIncomplete = true;
            ++Counts.BadCost;
            NoteShortEndpoint(Counts, bShort, "cost");
            continue;
        }
        Candidate.Risk = ExposureRisk(UnitState, Tile, Enemies, Reaches, Weights);
        if (!IsRoutineBlueExposureAllowed(StartRisk, Candidate.Risk))
        {
            ++Counts.Exposed;
            NoteShortEndpoint(Counts, bShort, "exposure");
            continue;
        }
        Penalty = 0.0;
        if (RouteTempo != none)
            Penalty = RouteTempo.PenaltyFor(UnitState.ObjectID, MarkerGoal, Tile, CurrentTurn);
        Candidate.PositionValue = SweepLocalGain(Progress, StartRisk, Candidate.Risk,
            StartSquad, SquadPositionScore(UnitState, Tile), Cost, Penalty);
        Candidate.Destination = Tile;
        if (Progress >= 1.0 && Candidate.PositionValue >= FMax(1.0, default.MinimumPositionGain))
            Candidates.AddItem(Candidate);
        else if (WorthSweepStep(Progress, TileDistance(UnitState.TileLocation, Tile),
            Cost, ShortCheck.CostLimit, StartRisk, Candidate.Risk, Candidate.PositionValue, Penalty))
        {
            ShortCheck.Steps.AddItem(Candidate);
            ShortCheck.StepOutcome = "held";
        }
        else if (Progress <= 0.5 && bDetours && Penalty <= 0.0 && Cost <= ShortCheck.CostLimit
            && (Candidate.Risk < StartRisk || (Candidate.Risk <= StartRisk
                && NearestSupportDistance(UnitState, Tile) + 1.0 <= StartSupport))
            && OpensSweepEdge(Tile, Tiles, FirstGoal, SecondGoal, StartFirst, StartSecond))
        {
            Candidate.PositionValue = 0.5;
            ShortCheck.Steps.AddItem(Candidate);
            ShortCheck.StepOutcome = "detour";
        }
        else
        {
            ++Counts.LowGain;
            NoteShortEndpoint(Counts, bShort, "gain");
            continue;
        }
        if (bShort)
        {
            NoteShortEndpoint(Counts, true, "ranked");
            ShortCheck.Outcome = "ranked";
        }
    }
    ShortCheck.Ranked = Candidates.Length + ShortCheck.Steps.Length;
    ShortCheck.UnsafeEnds = Counts.Hazard + Counts.Explosion + Counts.Exposed + Counts.ConfirmedDelay;
    ShortCheck.bIncomplete = ShortCheck.bIncomplete || Counts.UnknownTile > 0 || Counts.Delayed != Counts.ConfirmedDelay;
    ShortCheck.EndpointSummary = DescribeSweepEndpoints(Counts, ShortCheck.Ranked);
    if (ShortCheck.Steps.Length > 0)
    {
        PrioritizeRoutineLocalCandidates(ShortCheck.Steps);
        Reason = "sweep_step_held";
    }
    if (Candidates.Length > 0)
    {
        PrioritizeRoutineLocalCandidates(Candidates);
        Reason = "sweep_local_candidates_ready";
    }
}

/** Validate the actual cache path (not just the sampled endpoint).
 * All steps must fit one blue AP, known safe terrain and squad support.
 * Reuse the same contact/cover/concealment work pool; Unknown is not Clear.
 * A rejected path consumes only the checks actually performed.
 * On success InitialRisk and PeakRisk report the same exposure sample
 * used by the gate, so callers can rank it without another LOS pass.
 * Increment UnsafePaths once for a proven hazard, never for a missing read.
 */
private static function bool CheckSweepLocalPath(XComGameState_Unit UnitState,
    X2ReachableTilesCache Cache, float MaxCost, TTile Destination, const out array<TTile> Path,
    const out array<TTile> ReadyExplosionBounds, const out array<StateObjectReference> Enemies,
    const out array<float> Reaches, const out array<float> Weights,
    const out array<StateObjectReference> ContactUnits, const out array<StateObjectReference> ContactInteractives,
    bool bContactSnapshotComplete, string ContactSnapshotReason, APX_HazardKnowledge Hazards,
    out int RemainingContactDetectors, out int RemainingContactTiles, out int RemainingContactLOS,
    out int RemainingTempoCoverChecks, out int RemainingConcealmentChecks,
    out string Evidence, out string Reason, optional out float PeakRisk,
    optional APX_ExplosiveCoverKnowledge ExplosionSnapshot, optional out float InitialRisk,
    optional out int UnsafePaths)
{
    local int Step, ContactStatus;
    local float StartSupport, StartRisk;
    local string ContactReason, ConcealmentReason;

    Evidence = "";
    Reason = "sweep_local_native_path_rejected";
    if (Path.Length < 2 || Path.Length > 64 || Path[0] != UnitState.TileLocation
        || Path[Path.Length - 1] != Destination || !Cache.IsTileReachable(Destination)
        || ReadDetonationPathAP(Cache, Path, MaxCost, 1) != 1)
        return false;
    StartSupport = NearestSupportDistance(UnitState, UnitState.TileLocation);
    Reason = "sweep_local_unsafe_step";
    for (Step = 1; Step < Path.Length; ++Step)
    {
        if (!IsKnownCombatTile(Path[Step])
            || !class'APX_FullIntel'.static.CanPlanAtTile(UnitState, Path[Step]))
            return false;
        if (class'APX_HazardKnowledge'.static.HasBlockingHazard(UnitState, Path[Step])
            || class'APX_ExplosiveCoverKnowledge'.static.IsInReadyExplosionBounds(Path[Step], ReadyExplosionBounds))
        {
            ++UnsafePaths;
            return false;
        }
        if (!IsSweepLocalDelayedSafe(Hazards, Path[Step], UnsafePaths)
            || !IsSupportedAdvanceStep(StartSupport, NearestSupportDistance(UnitState, Path[Step])))
            return false;
    }
    StartRisk = ExposureRisk(UnitState, UnitState.TileLocation, Enemies, Reaches, Weights);
    InitialRisk = StartRisk;
    Reason = "sweep_local_exposure_rejected";
    if (!BlueRouteExposureSafe(UnitState, Path, Enemies, Reaches, Weights, StartRisk, PeakRisk))
    {
        ++UnsafePaths;
        return false;
    }
    ContactStatus = class'APX_ContactEnvelope'.static.AssessRoute(UnitState, Path, ContactUnits,
        ContactInteractives, bContactSnapshotComplete, ContactSnapshotReason, 0,
        RemainingContactDetectors, RemainingContactTiles, RemainingContactLOS, ContactReason, true);
    if (ContactStatus != 0)
    {
        Reason = "sweep_local_contact_rejected_" $ ContactStatus $ "_" $ ContactReason;
        return false;
    }
    Reason = "sweep_local_explosive_or_cover_budget";
    if (!BlueRouteExplosiveSafe(UnitState, Path, Enemies, RemainingTempoCoverChecks, ExplosionSnapshot))
        return false;
    if (class'APX_ConcealmentPlanner'.static.InspectPathRisk(UnitState, Path,
        ConcealmentReason, RemainingConcealmentChecks))
    {
        Reason = "sweep_local_concealment_rejected_" $ ConcealmentReason;
        return false;
    }
    Evidence = class'APX_ContactEnvelope'.static.DescribeRouteContact(
        ContactStatus, ContactReason, RemainingContactDetectors, RemainingContactTiles, RemainingContactLOS);
    Reason = "sweep_local_clear_progress";
    return true;
}

/** Test the exact native arm order before trading idle AP for a short move.
 * Require two ordinary points and the ability's actual cost after one blue.
 * A valid squadsight or peek target at the origin also rules out this retry.
 */
static function XComGameState_Ability RepeatReactionShot(XComGameState_Unit Soldier,
    XComGameState_Ability Arm, const out array<StateObjectReference> Immediate, out string Reason)
{
    local XComGameState_Ability Shot;
    local array<name> Points;

    Reason = "not_full_ap";
    if (Soldier == none || !Soldier.IsAbleToAct() || Soldier.NumActionPoints('standard') < 2
        || Soldier.NumActionPointsForMoving() < 2)
        return none;
    Reason = "move_or_reserve_unavailable";
    if (!HasLegalMove(Soldier) || !ActionPointsAfterBlueMove(Soldier, Points)
        || Points.Length == 0 || !CanAttackWithActionPoints(Arm, Soldier, Points))
        return none;
    Reason = "reaction_unknown";
    Shot = class'APX_CombatPlanner'.static.ResolveStockReactionShot(Soldier, Arm);
    if (Shot == none || Shot.GetMyTemplate() == none || Shot.GetMyTemplate().AbilityTargetStyle == none
        || Shot.GetMyTemplate().AbilityTargetStyle.Class != class'X2AbilityTarget_Single')
        return none;
    Reason = "current_target";
    if (class'APX_CombatPlanner'.static.HasPlausibleLocalReactionLane(Soldier, Arm, Immediate))
        return none;
    return Shot;
}

/** Preserve the usual opening evidence for a revealed step into first contact.
 * A step to the intended group is considered only after all other detectors
 * passed the independent full-route check. Require an actual one-step native
 * sight sample so an earlier contact cannot be hidden on a longer route.
 */
private static function bool ConfirmRepeatOpening(XComGameState_Unit Soldier,
    const out array<TTile> Path, const out array<StateObjectReference> ContactUnits,
    const out array<StateObjectReference> ContactInteractives, out int RemainingContactDetectors,
    out int RemainingContactTiles, out int RemainingContactLOS, out string Evidence)
{
    local int ContactStatus, RevealedContactSlot;
    local string ContactReason;

    if (Path.Length != 2)
        return false;
    ContactStatus = class'APX_ContactEnvelope'.static.AssessRoute(Soldier, Path, ContactUnits,
        ContactInteractives, true, "repeat_overwatch", 0, RemainingContactDetectors,
        RemainingContactTiles, RemainingContactLOS, ContactReason, true, RevealedContactSlot);
    if (ContactStatus != 1 || ContactReason != "revealed_native_geometry_los" || RevealedContactSlot <= 0)
        return false;
    Evidence = class'APX_ContactEnvelope'.static.DescribeRouteContact(ContactStatus, ContactReason,
        RemainingContactDetectors, RemainingContactTiles, RemainingContactLOS)
        @ "opening_slot=" $ RevealedContactSlot;
    return true;
}

/** Qualify a nearby, unvisited endpoint before asking the cache for a native path. */
private static function bool RepeatEndpointAllowed(XComGameState_Unit Soldier,
    X2ReachableTilesCache Cache, TTile Tile, bool bOpening, float StartSupport,
    const out array<TTile> BlockedEndpoints)
{
    return Tile != Soldier.TileLocation && (!bOpening || TileDistance(Soldier.TileLocation, Tile) <= 1.5)
        && !RoutineEndpointBlocked(Tile, BlockedEndpoints, true, 0)
        && Cache.IsTileReachable(Tile) && IsKnownCombatTile(Tile)
        && IsSupportedCombatDestination(Soldier, Tile)
        && IsSupportedAdvanceDestination(StartSupport, NearestSupportDistance(Soldier, Tile));
}

/** Build a bounded route and debit the worst-case origin and path exposure rays
 * once. The full route check that follows also returns its peak risk for ranking.
 */
private static function bool BuildRepeatPath(X2ReachableTilesCache Cache, TTile Tile,
    bool bOpening, int EnemyCount, out int RemainingLOS, out array<TTile> Path, out string Reason)
{
    Path.Length = 0;
    Reason = "path_unavailable";
    if (!Cache.BuildPathToTile(Tile, Path) || Path.Length < 2 || Path.Length > 4
        || (bOpening && Path.Length != 2))
        return false;
    Reason = "risk_budget";
    if (EnemyCount <= 0 || RemainingLOS < Path.Length * EnemyCount)
        return false;
    RemainingLOS -= Path.Length * EnemyCount;
    return true;
}

/** Rank the same short sample by progress in tiles. The ranking only
 * chooses which routes to validate. No gain or safety is inferred yet.
 */
private static function NoteRepeatStep(TTile Origin, TTile Tile, TTile Goal,
    out array<RepeatStep> Steps)
{
    local RepeatStep Entry;

    Entry.PositionValue = TileDistance(Origin, Goal) - TileDistance(Tile, Goal);
    if (Entry.PositionValue < 1.0 || Steps.Find('Destination', Tile) != INDEX_NONE)
        return;
    Entry.Destination = Tile;
    Steps.AddItem(Entry);
}

/** Cache a tile's spacing and support only for a progress tie or a verified path.
 * The current decision owns the array. Negative and zero scores are valid. */
private static function float RepeatSupport(XComGameState_Unit Soldier, out array<RepeatStep> Steps, int Index)
{
    if (!Steps[Index].bScored)
    {
        Steps[Index].Squad = SquadPositionScore(Soldier, Steps[Index].Destination);
        Steps[Index].bScored = true;
    }
    return Steps[Index].Squad;
}

/** Resolve equal progress by squad position, then by a stable tile order.
 * No comparison here implies that the route to a tile is safe. */
private static function bool PreferRepeatStep(RepeatStep Candidate, RepeatStep Current)
{
    if (Candidate.Squad != Current.Squad)
        return Candidate.Squad > Current.Squad;
    if (Candidate.Destination.X != Current.Destination.X)
        return Candidate.Destination.X < Current.Destination.X;
    if (Candidate.Destination.Y != Current.Destination.Y)
        return Candidate.Destination.Y < Current.Destination.Y;
    return Candidate.Destination.Z < Current.Destination.Z;
}

/** Select only the next highest-progress group before reading its support.
 * Return true if a tie crosses the fourth path slot. Other movement searches
 * keep their existing ranking and never evaluate these extra squad scores. */
private static function bool RankRepeatSteps(XComGameState_Unit Soldier, out array<RepeatStep> Steps)
{
    local int Rank, Index, BestIndex, PriorityCount;
    local RepeatStep Swap;
    local bool bCutTie;

    PriorityCount = Min(4, Steps.Length);
    for (Rank = 0; Rank < PriorityCount; ++Rank)
    {
        BestIndex = Rank;
        for (Index = Rank + 1; Index < Steps.Length; ++Index)
        {
            if (Steps[Index].PositionValue > Steps[BestIndex].PositionValue)
                BestIndex = Index;
        }
        for (Index = Rank; Index < Steps.Length; ++Index)
        {
            if (Index == BestIndex || Steps[Index].PositionValue != Steps[BestIndex].PositionValue)
                continue;
            if (Rank == 3)
                bCutTie = true;
            RepeatSupport(Soldier, Steps, BestIndex);
            RepeatSupport(Soldier, Steps, Index);
            if (PreferRepeatStep(Steps[Index], Steps[BestIndex]))
                BestIndex = Index;
        }
        if (BestIndex != Rank)
        {
            Swap = Steps[Rank];
            Steps[Rank] = Steps[BestIndex];
            Steps[BestIndex] = Swap;
        }
    }
    return bCutTie;
}

/** Summarize only the unique advancing steps of this fallback. Checked
 * includes a lane veto before a path build. Skips are not unsafe routes. */
private static function string DescribeRepeatSteps(const out array<RepeatStep> Steps,
    int Checked, int Builds, bool bCutTie)
{
    local int Index;
    local string Detail;
    local TTile Tile;

    Detail = "steps=" $ Steps.Length @ "checked=" $ Checked @ "skipped=" $ (Steps.Length - Checked)
        @ "builds=" $ Builds @ "cut_tie=" $ string(bCutTie);
    if (bCutTie)
    {
        Tile = Steps[3].Destination;
        Detail = Detail @ "cutoff=" $ Tile.X $ "," $ Tile.Y $ "," $ Tile.Z $ "," $ Steps[3].Squad;
    }
    for (Index = 0; Index < Checked; ++Index)
    {
        Tile = Steps[Index].Destination;
        Detail = Detail @ "step=" $ Tile.X $ "," $ Tile.Y $ "," $ Tile.Z $ "," $ Steps[Index].Outcome;
    }
    return Detail;
}

/** Only after the covered lane search found no candidate. Use its sample
 * and up to four unused builds. Adjacent steps already have a zero lane.
 * For a farther step require an independent zero before trying the path.
 * No group is excluded from detection. Charge peak risk, not just the end.
 */
private static function bool CompareRepeatSteps(XComGameState_Unit Soldier, XComGameState_Ability Shot,
    int HistoryIndex, X2ReachableTilesCache Cache, float Limit, out array<RepeatStep> Steps,
    const out array<TTile> Bounds, const out array<StateObjectReference> Enemies,
    const out array<float> Reaches, const out array<float> Weights,
    const out array<StateObjectReference> ContactUnits, const out array<StateObjectReference> ContactInteractives,
    APX_ExplosiveCoverKnowledge ExplosionSnapshot, APX_HazardKnowledge Hazards,
    out int RemainingContactDetectors, out int RemainingContactTiles, out int RemainingContactLOS,
    out int RemainingTempoCoverChecks, out int RemainingConcealmentChecks,
    TTile MarkerGoal, APX_RouteTempo RouteTempo, int Turn, float ArmScore,
    out array<TTile> Path, out string Evidence, out string Reason, out float ProgressGain,
    out string LaneEvidence)
{
    local int Index, LaneGroup, Checked, Builds;
    local bool bCutTie;
    local float Cost, StartRisk, PeakRisk, Gain, Penalty, Progress, StartSquad;
    local TTile Tile;
    local array<TTile> CandidatePath;
    local string CandidateEvidence, Comparison;

    bCutTie = RankRepeatSteps(Soldier, Steps);
    StartSquad = SquadPositionScore(Soldier, Soldier.TileLocation);
    for (Index = 0; Index < Min(4, Steps.Length); ++Index)
    {
        if (RemainingContactTiles <= 0 || RemainingContactLOS <= 0 || RemainingTempoCoverChecks <= 0
            || !class'APX_ContactEnvelope'.static.HasRoutinePairBudget(1, ContactUnits.Length, RemainingContactDetectors))
        {
            Reason = "inspection_budget";
            break;
        }
        ++Checked;
        Tile = Steps[Index].Destination;
        Progress = Steps[Index].PositionValue;
        LaneGroup = 0;
        if (TileDistance(Soldier.TileLocation, Tile) > 1.5)
            LaneGroup = class'APX_ContactEnvelope'.static.RepeatLaneGroup(Soldier, Shot, Tile,
                HistoryIndex, ContactUnits, RemainingContactDetectors, RemainingContactLOS);
        Reason = "step_lane_not_clear";
        if (LaneGroup < 0)
            Reason = "step_lane_unknown";
        if (Path.Length == 0)
            LaneEvidence = "origin_lane=0 new_lane=" $ LaneGroup @ "progress=" $ Progress;
        if (LaneGroup != 0)
        {
            Steps[Index].Outcome = Reason;
            continue;
        }
        ++Builds;
        if (!BuildRepeatPath(Cache, Tile, false, Enemies.Length, RemainingContactLOS, CandidatePath, Reason))
        {
            Steps[Index].Outcome = Reason;
            continue;
        }
        if (!CheckSweepLocalPath(Soldier, Cache, Limit, Tile, CandidatePath, Bounds,
            Enemies, Reaches, Weights, ContactUnits, ContactInteractives, true, "repeat_overwatch",
            Hazards, RemainingContactDetectors, RemainingContactTiles, RemainingContactLOS,
            RemainingTempoCoverChecks, RemainingConcealmentChecks, CandidateEvidence, Reason,
            PeakRisk, ExplosionSnapshot, StartRisk))
        {
            Steps[Index].Outcome = Reason;
            continue;
        }
        Cost = Cache.GetPathCostToTile(Tile);
        Reason = "step_cost_unavailable";
        if (Cost <= 0.0 || Cost > Limit)
        {
            Steps[Index].Outcome = Reason;
            continue;
        }
        Penalty = RouteTempo.PenaltyFor(Soldier.ObjectID, MarkerGoal, Tile, Turn);
        Gain = SweepLocalGain(Progress, StartRisk, PeakRisk, StartSquad,
            RepeatSupport(Soldier, Steps, Index), Cost, Penalty);
        Comparison = "origin_lane=0 new_lane=0 progress=" $ Progress @ "travel_cost=" $ Cost
            @ "origin_risk=" $ StartRisk @ "peak_risk=" $ PeakRisk @ "memory_cost=" $ Penalty @ "step_gain=" $ Gain;
        if (Path.Length == 0)
            LaneEvidence = Comparison;
        Reason = "step_gain_insufficient";
        if (Gain < FMax(1.0, default.MinimumPositionGain) || Gain <= ArmScore)
        {
            Steps[Index].Outcome = Reason;
            continue;
        }
        Steps[Index].Outcome = "qualified";
        if (Gain <= ProgressGain)
            continue;
        ProgressGain = Gain;
        Path = CandidatePath;
        LaneEvidence = Comparison;
        Evidence = CandidateEvidence @ "repeat_overwatch=sweep_progress followup=ap_only" @ Comparison;
    }
    LaneEvidence = LaneEvidence @ DescribeRepeatSteps(Steps, Checked, Builds, bCutTie);
    if (Path.Length == 0)
        return false;
    Reason = "sweep_progress";
    return true;
}

/** Compare a repeated arm with nearby native positions for just the winning actor.
 * The controller supplies a complete snapshot. Sample at most 24 local endpoints,
 * build at most four paths of at most three steps, reusing remaining decision budgets.
 * A newly revealed contact is limited to one step and still goes through preparation.
 * bOwnSweep certifies this actor's failed native query during this decision.
 * Only verified no-contact progress returns a positive ProgressGain in score points.
 * LaneEvidence records -1 for no result, 0 for no direct line or a covered group ID.
 */
static function bool ChooseRepeatOverwatchMove(XComGameState_Unit Soldier,
    XComGameState_Ability Arm, int HistoryIndex, bool bCombat,
    const out array<TTile> BlockedEndpoints, const out array<StateObjectReference> ContactUnits,
    const out array<StateObjectReference> ContactInteractives, APX_ExplosiveCoverKnowledge ExplosionSnapshot,
    APX_HazardKnowledge Hazards, out int RemainingContactDetectors, out int RemainingContactTiles,
    out int RemainingContactLOS, out int RemainingTempoCoverChecks, out int RemainingConcealmentChecks,
    out array<TTile> Path, out string Evidence, out string Reason,
    bool bOwnSweep, TTile SweepGoal, TTile MarkerGoal, APX_RouteTempo RouteTempo,
    int Turn, float ArmScore, out float ProgressGain, out string LaneEvidence)
{
    local XGUnit Visualizer;
    local X2ReachableTilesCache Cache;
    local XComGameState_Ability Shot;
    local TTile Origin, Tile;
    local array<TTile> Tiles, CandidatePath, Bounds;
    local array<StateObjectReference> Enemies, Immediate, OtherDetectors;
    local array<float> Reaches, Weights;
    local int Index, LaneGroup, Probes, StartLane;
    local float MaxCost, Risk, BestRisk, StartSupport;
    local string CandidateEvidence;
    local bool bOpening, bCompareSteps;
    local array<RepeatStep> Steps;

    ProgressGain = 0.0;
    LaneEvidence = "origin_lane=-1 new_lane=-1";
    Path.Length = 0;
    Evidence = "";
    GetImmediateThreats(Soldier, Immediate);
    Shot = RepeatReactionShot(Soldier, Arm, Immediate, Reason);
    if (Shot == none)
        return false;
    StartLane = class'APX_ContactEnvelope'.static.RepeatLaneGroup(Soldier, Shot, Soldier.TileLocation,
        HistoryIndex, ContactUnits, RemainingContactDetectors, RemainingContactLOS);
    LaneEvidence = "origin_lane=" $ StartLane @ "new_lane=-1";
    Reason = "origin_lane_unknown";
    if (StartLane > 0)
        Reason = "origin_lane_present";
    if (StartLane != 0)
        return false;
    Reason = "cache_unavailable";
    Visualizer = XGUnit(Soldier.GetVisualizer());
    if (Visualizer == none || Visualizer.m_kReachableTilesCache == none)
        return false;
    Cache = Visualizer.m_kReachableTilesCache;
    Cache.UpdateTileCacheIfNeeded();
    Cache.GetCacheOriginAndMaxCost(Origin, MaxCost);
    MaxCost = FMin(MaxCost, Visualizer.GetMobility());
    if (Origin != Soldier.TileLocation || MaxCost <= 0.0)
        return false;
    Enemies = ContactUnits;
    FilterLiveThreats(Soldier, Enemies);
    GetMeleeThreatReaches(Soldier, Enemies, Reaches);
    GetThreatWeights(Soldier, Enemies, Weights);
    class'APX_ExplosiveCoverKnowledge'.static.ReadDecisionExplosionBounds(Soldier, Bounds, ExplosionSnapshot);
    bOpening = !bCombat && Immediate.Length == 0 && !Soldier.IsConcealed();
    bCompareSteps = bOpening && bOwnSweep && RouteTempo != none && Enemies.Length > 0;
    StartSupport = NearestSupportDistance(Soldier, Origin);
    Cache.GetAllPathableTiles(Tiles, FMin(MaxCost, 4.5));
    Reason = "no_covered_lane";
    for (Index = 0; Index < Min(24, Tiles.Length) && Probes < 4; ++Index)
    {
        if (RemainingContactTiles <= 0 || RemainingContactLOS <= 0 || RemainingTempoCoverChecks <= 0
            || !class'APX_ContactEnvelope'.static.HasRoutinePairBudget(2, ContactUnits.Length, RemainingContactDetectors))
        {
            bCompareSteps = false;
            Reason = "inspection_budget";
            break;
        }
        Tile = Tiles[Index];
        if (bCompareSteps && Steps.Find('Destination', Tile) != INDEX_NONE)
            continue;
        if (!RepeatEndpointAllowed(Soldier, Cache, Tile, bOpening && !bCompareSteps, StartSupport, BlockedEndpoints))
            continue;
        // Longer approaches cannot open contact. Defer their lane reads
        // until every original one-step option has had priority.
        if (bCompareSteps && TileDistance(Origin, Tile) > 1.5)
        {
            NoteRepeatStep(Origin, Tile, SweepGoal, Steps);
            continue;
        }
        LaneGroup = class'APX_ContactEnvelope'.static.RepeatLaneGroup(Soldier, Shot, Tile,
            HistoryIndex, ContactUnits, RemainingContactDetectors, RemainingContactLOS);
        if (LaneGroup >= 0 && bCompareSteps)
            LaneEvidence = "origin_lane=0 new_lane=" $ LaneGroup;
        if (LaneGroup == 0 && bCompareSteps)
            NoteRepeatStep(Origin, Tile, SweepGoal, Steps);
        if (LaneGroup <= 0)
            continue;
        // A covered line requires the original group checks, even if they fail.
        bCompareSteps = false;
        Reason = "other_or_unknown_group";
        if (!class'APX_ContactEnvelope'.static.RepeatRouteDetectors(Soldier, LaneGroup, HistoryIndex,
            bCombat, Immediate, ContactUnits, OtherDetectors, RemainingContactDetectors))
            continue;
        ++Probes;
        if (!BuildRepeatPath(Cache, Tile, bOpening, Enemies.Length, RemainingContactLOS, CandidatePath, Reason))
            continue;
        if (!CheckSweepLocalPath(Soldier, Cache, MaxCost, Tile, CandidatePath, Bounds,
            Enemies, Reaches, Weights, OtherDetectors, ContactInteractives, true, "repeat_overwatch",
            Hazards, RemainingContactDetectors, RemainingContactTiles, RemainingContactLOS,
            RemainingTempoCoverChecks, RemainingConcealmentChecks, CandidateEvidence, Reason, Risk, ExplosionSnapshot))
            continue;
        Reason = "opening_unverified";
        if (bOpening && !ConfirmRepeatOpening(Soldier, CandidatePath, ContactUnits, ContactInteractives,
            RemainingContactDetectors, RemainingContactTiles, RemainingContactLOS, CandidateEvidence))
            continue;
        if (Path.Length == 0 || Risk < BestRisk || (Risk == BestRisk && CandidatePath.Length < Path.Length))
        {
            Path = CandidatePath;
            BestRisk = Risk;
            LaneEvidence = "origin_lane=0 new_lane=" $ LaneGroup;
            Evidence = CandidateEvidence @ "repeat_overwatch=covered_lane group=" $ LaneGroup
                @ "peak_risk=" $ Risk @ "followup=ap_only";
            if (bCombat && !Soldier.IsConcealed())
                Evidence = Evidence @ "contact_scope=other_groups";
        }
    }
    if (bCompareSteps && Steps.Length == 0)
        LaneEvidence = LaneEvidence @ DescribeRepeatSteps(Steps, 0, 0, false);
    if (Path.Length == 0 && Probes == 0 && bCompareSteps && Steps.Length > 0)
        return CompareRepeatSteps(Soldier, Shot, HistoryIndex, Cache, FMin(MaxCost, 4.5), Steps,
            Bounds, Enemies, Reaches, Weights, ContactUnits, ContactInteractives, ExplosionSnapshot, Hazards,
            RemainingContactDetectors, RemainingContactTiles, RemainingContactLOS,
            RemainingTempoCoverChecks, RemainingConcealmentChecks, MarkerGoal, RouteTempo, Turn,
            ArmScore, Path, Evidence, Reason, ProgressGain, LaneEvidence);
    if (Path.Length == 0)
        return false;
    Reason = "covered_lane";
    return true;
}

/** A pre-stop Sweep approach requires two current standard points and
 * the ability to move with them. A cheaper offer alone is insufficient.
 * Call before path work and again after the last native offer read.
 */
static function bool HasSweepMovePoints(XComGameState_Unit UnitState)
{
    return UnitState != none && UnitState.NumActionPoints('standard') >= 2
        && UnitState.NumActionPointsForMoving() >= 2;
}

/** One bounded local fallback after two distinct native queries returned false.
 * bStepPass reuses the saved endpoints and never scans the cache list again.
 * Try this soldier's share of at most six ranked endpoints. On success
 * preserve a standard AP and publish only the fully checked path. On failure
 * retain the stop with the actual last rejection and sampled/probed counts.
 */
private static function bool TrySweepLocalStep(XComGameState_Unit UnitState, XGUnit UnitVisualizer,
    TTile FirstGoal, TTile SecondGoal, TTile MarkerGoal,
    const out array<TTile> BlockedEndpoints, const out array<TTile> ReadyExplosionBounds,
    const out array<StateObjectReference> Enemies, const out array<float> Reaches,
    const out array<float> Weights, const out array<StateObjectReference> ContactUnits,
    const out array<StateObjectReference> ContactInteractives, bool bContactSnapshotComplete,
    string ContactSnapshotReason, APX_RouteTempo RouteTempo, int CurrentTurn, APX_HazardKnowledge Hazards,
    out int RemainingContactDetectors, out int RemainingContactTiles, out int RemainingContactLOS,
    out int RemainingTempoCoverChecks, out int RemainingConcealmentChecks,
    out array<TTile> Path, out float Score, out string Evidence, out string Reason,
    out int Sampled, out int Probes, int SampleLimit, int ProbeLimit, out SweepShortTrace ShortCheck,
    optional APX_ExplosiveCoverKnowledge ExplosionSnapshot, optional bool bStepPass)
{
    local X2ReachableTilesCache Cache;
    local TTile Origin, Destination;
    local float MaxCost, PathLimit, PeakRisk, InitialRisk;
    local array<LocalRouteCandidate> Candidates;
    local array<TTile> CandidatePath;
    local int Index;
    local bool bShort;

    Path.Length = 0;
    Score = 0.0;
    Evidence = "";
    Sampled = 0;
    Probes = 0;
    if (!bStepPass)
        ShortCheck.Outcome = "not_checked";
    Reason = "sweep_local_not_qualified";
    if ((!bStepPass && SampleLimit <= 0) || ProbeLimit <= 0 || UnitState == none
        || UnitVisualizer == none || !bContactSnapshotComplete || FirstGoal == SecondGoal
        || !UnitState.IsAbleToAct() || !HasSweepMovePoints(UnitState) || !HasLegalMove(UnitState))
        return false;
    Cache = UnitVisualizer.m_kReachableTilesCache;
    if (Cache == none)
        return false;
    Reason = "sweep_local_inspection_budget";
    if (RemainingContactTiles <= 0 || RemainingContactDetectors <= 0 || RemainingContactLOS <= 0
        || RemainingTempoCoverChecks <= 0 || (UnitState.IsConcealed() && RemainingConcealmentChecks <= 0))
        return false;
    Cache.UpdateTileCacheIfNeeded();
    Cache.GetCacheOriginAndMaxCost(Origin, MaxCost);
    MaxCost = FMin(MaxCost, UnitVisualizer.GetMobility());
    Reason = "sweep_local_cache_unavailable";
    if (Origin != UnitState.TileLocation || MaxCost <= 0.0)
        return false;
    if (bStepPass)
    {
        if (Origin != ShortCheck.Origin)
            return false;
        Candidates = ShortCheck.Steps;
    }
    else
    {
        CollectSweepLocalCandidates(UnitState, Cache, MaxCost, FirstGoal, SecondGoal, MarkerGoal,
            BlockedEndpoints, ReadyExplosionBounds, Enemies, Reaches, Weights, RouteTempo, CurrentTurn,
            Hazards, Candidates, Sampled, Reason, SampleLimit, ShortCheck);
    }
    for (Index = 0; Index < Min(ProbeLimit, Candidates.Length); ++Index)
    {
        if (RemainingContactTiles <= 0 || RemainingContactDetectors <= 0 || RemainingContactLOS <= 0
            || RemainingTempoCoverChecks <= 0 || (UnitState.IsConcealed() && RemainingConcealmentChecks <= 0))
        {
            Reason = "sweep_local_inspection_budget";
            break;
        }
        Destination = Candidates[Index].Destination;
        bShort = class'APX_PlantInteractionKnowledge'.static.ContainsTile(ShortCheck.Tiles, Destination);
        PathLimit = MaxCost;
        if (bShort)
            ++ShortCheck.Probes;
        if (bStepPass || (bShort && (Cache.GetPathCostToTile(Destination) <= ShortCheck.CostLimit
            || !class'APX_LastSoldier'.static.IsAlone(UnitState))))
            PathLimit = FMin(MaxCost, ShortCheck.CostLimit);
        ++Probes;
        CandidatePath.Length = 0;
        Reason = "sweep_local_native_path_rejected";
        if (!Cache.BuildPathToTile(Destination, CandidatePath)
            || !CheckSweepLocalPath(UnitState, Cache, PathLimit, Destination, CandidatePath,
            ReadyExplosionBounds, Enemies, Reaches, Weights, ContactUnits, ContactInteractives,
            bContactSnapshotComplete, ContactSnapshotReason, Hazards, RemainingContactDetectors,
            RemainingContactTiles, RemainingContactLOS, RemainingTempoCoverChecks,
            RemainingConcealmentChecks, Evidence, Reason, PeakRisk, ExplosionSnapshot, InitialRisk,
            ShortCheck.UnsafePaths))
        {
            if (bShort)
                ShortCheck.Outcome = Reason;
            continue;
        }
        if (bStepPass && PeakRisk > InitialRisk)
        {
            Reason = "sweep_step_exposed";
            Evidence = "";
            if (bShort)
                ShortCheck.Outcome = Reason;
            continue;
        }
        if (!UnitState.IsAbleToAct() || !HasSweepMovePoints(UnitState) || !HasLegalMove(UnitState))
        {
            Evidence = "";
            Reason = "sweep_local_move_no_longer_legal";
            if (bShort)
                ShortCheck.Outcome = Reason;
            return false;
        }
        if (bShort)
            ShortCheck.Outcome = "verified";
        if (bStepPass)
            Reason = "sweep_step_clear";
        Path = CandidatePath;
        Score = ScoreOrdinaryRouteCandidate(Candidates[Index].PositionValue);
        Evidence = Evidence @ "goal_source=map_objective_sweep_local"
            @ "memory_goal_x=" $ MarkerGoal.X @ "memory_goal_y=" $ MarkerGoal.Y @ "memory_goal_z=" $ MarkerGoal.Z
            @ "sweep_local_end_x=" $ Destination.X @ "sweep_local_end_y=" $ Destination.Y
            @ "sweep_local_end_z=" $ Destination.Z;
        return true;
    }
    return false;
}

/** Divide remaining work across this actor and the ones still to come.
 * Integer division rounds down. Unspent work stays in the pool.
 */
private static function int SweepWorkShare(int Available, int SoldiersLeft)
{
    if (SoldiersLeft < 1 || Available < 1)
        return 0;
    return Available / SoldiersLeft;
}

/** Require the owner's retry tile in this partner's own eligible goals.
 * Return shared_goal if preferred, shared_other for another preference,
 * or an empty string on missing evidence. Only the shared tile may guide
 * local progress, even if a different goal ranked first for this partner.
 */
private static function string SweepPartnerRank(XComGameState_Unit UnitState,
    const out array<StateObjectReference> Enemies, const out array<TTile> FailedSweepGoal,
    const out array<TTile> SharedRetryGoal)
{
    local TTile Preferred;

    if (FailedSweepGoal.Length != 1 || SharedRetryGoal.Length != 1)
        return "";
    if (!SelectMapSweepFallbackGoal(UnitState, Enemies, Preferred, FailedSweepGoal, SharedRetryGoal))
        return "";
    if (Preferred == SharedRetryGoal[0])
        return "shared_goal";
    return "shared_other";
}

/** The first owner tries one distinct Sweep goal. Two actual native
 * failures unlock local cache checks for the same pair in this frame.
 * Later actors supply their own failed first query, cache and safety checks.
 * Charge only the samples and local paths actually attempted. A fresh
 * instance belongs to each soldier. A second call for the same soldier
 * only consumes retained steps after the entire ordinary pass failed.
 */
function bool ChooseSweepStopAlternative(XComGameState_Unit UnitState, TTile MarkerGoal,
    const out array<TTile> FailedSweepGoal, const out array<TTile> BlockedEndpoints,
    const out array<StateObjectReference> ContactUnits, const out array<StateObjectReference> ContactInteractives,
    bool bContactSnapshotComplete, string ContactSnapshotReason, APX_RouteTempo RouteTempo,
    int CurrentTurn, APX_ExplosiveCoverKnowledge ExplosionSnapshot,
    out int RemainingContactDetectors, out int RemainingContactTiles, out int RemainingContactLOS,
    out int RemainingTempoCoverChecks, out int RemainingConcealmentChecks,
    out array<TTile> Path, out float Score, out string Evidence, out string Reason,
    out array<TTile> SharedRetryGoal, int SoldiersLeft, out int SamplesLeft, out int ProbesLeft,
    optional string FirstReason, optional APX_HazardKnowledge LocalHazards, optional bool bStepPass)
{
    local XGUnit UnitVisualizer;
    local array<TTile> AttemptedSweepGoal;
    local int LocalSampled, LocalProbes;
    local string PartnerRank;
    local bool bLocalFound;
    local int ProbeLimit;

    Path.Length = 0;
    Score = 0.0;
    Evidence = "";
    if (!bStepPass)
        Trial.Query = "sweep_query=not_checked";
    else
    {
        if (!HasSweepSteps() || SharedRetryGoal.Length != 1)
            return false;
        Trial.Trace.StepOutcome = "failed";
    }
    Reason = "sweep_retry_not_qualified";
    if (FailedSweepGoal.Length != 1 || UnitState == none || !bContactSnapshotComplete
        || !UnitState.IsAbleToAct() || !HasSweepMovePoints(UnitState) || !HasLegalMove(UnitState))
        return false;
    UnitVisualizer = XGUnit(UnitState.GetVisualizer());
    if (UnitVisualizer == none || UnitVisualizer.m_kReachableTilesCache == none)
        return false;

    if (!bStepPass)
    {
        GetVisibleThreats(UnitState, Trial.Enemies);
        Reason = "sweep_no_authorized_enemy";
        if (Trial.Enemies.Length == 0 || Trial.Enemies.Length > 64)
            return false;
        UnitVisualizer.m_kReachableTilesCache.UpdateTileCacheIfNeeded();
        class'APX_ExplosiveCoverKnowledge'.static.ReadDecisionExplosionBounds(
            UnitState, Trial.Bounds, ExplosionSnapshot);
        GetMeleeThreatReaches(UnitState, Trial.Enemies, Trial.Reaches);
        GetThreatWeights(UnitState, Trial.Enemies, Trial.Weights);
        if (SharedRetryGoal.Length == 0)
        {
            if (TryMapSweepFallback(UnitState, UnitVisualizer, Trial.Enemies,
                Trial.Reaches, Trial.Weights, ContactUnits, ContactInteractives,
                BlockedEndpoints, bContactSnapshotComplete, ContactSnapshotReason, RouteTempo, CurrentTurn,
                RemainingContactDetectors, RemainingContactTiles, RemainingContactLOS, RemainingTempoCoverChecks,
                RemainingConcealmentChecks, Path, Score, MarkerGoal, Evidence, Reason, Trial.Query,
                Trial.Bounds, AttemptedSweepGoal, FailedSweepGoal, ExplosionSnapshot))
            {
                Evidence = DescribeRouteSource(Evidence, 'sweep_stop_alternative');
                return true;
            }
            // Neither malformed paths nor rejected safety checks are native false.
            if (FirstReason != "sweep_native_path_unavailable" || Reason != "sweep_native_path_unavailable"
                || AttemptedSweepGoal.Length != 1)
                return false;
            SharedRetryGoal.AddItem(AttemptedSweepGoal[0]);
        }
        else
        {
            Reason = "sweep_local_partner_goal_unconfirmed";
            if (FirstReason != "sweep_native_path_unavailable")
                return false;
            PartnerRank = SweepPartnerRank(UnitState, Trial.Enemies, FailedSweepGoal, SharedRetryGoal);
            if (PartnerRank == "")
                return false;
            Trial.Query = "sweep_query=" $ PartnerRank @ "sweep_goal_x=" $ SharedRetryGoal[0].X
                @ "sweep_goal_y=" $ SharedRetryGoal[0].Y @ "sweep_goal_z=" $ SharedRetryGoal[0].Z;
        }
        PriceQuietGroups(UnitState, Trial.Enemies, Trial.Weights);
        ProbeLimit = SweepWorkShare(ProbesLeft, SoldiersLeft);
    }
    else
    {
        // Divide spare probes among only the soldiers with retained steps.
        ProbeLimit = Min(ProbesLeft, Max(1, SweepWorkShare(ProbesLeft, SoldiersLeft)));
    }
    bLocalFound = TrySweepLocalStep(UnitState, UnitVisualizer,
        FailedSweepGoal[0], SharedRetryGoal[0], MarkerGoal, BlockedEndpoints, Trial.Bounds,
        Trial.Enemies, Trial.Reaches, Trial.Weights, ContactUnits, ContactInteractives,
        bContactSnapshotComplete, ContactSnapshotReason, RouteTempo, CurrentTurn, LocalHazards,
        RemainingContactDetectors, RemainingContactTiles, RemainingContactLOS,
        RemainingTempoCoverChecks, RemainingConcealmentChecks, Path, Score, Evidence, Reason,
        LocalSampled, LocalProbes, SweepWorkShare(SamplesLeft, SoldiersLeft),
        ProbeLimit, Trial.Trace, ExplosionSnapshot, bStepPass);
    SamplesLeft -= LocalSampled;
    ProbesLeft -= LocalProbes;
    SweepSampled += LocalSampled;
    SweepProbed += LocalProbes;
    Trial.LocalReason = Reason;
    if (bLocalFound)
    {
        // Record only a verified local proposal. The controller and the
        // engine can still reject it before or during submission.
        Trial.Query = Trial.Query @ "sweep_end=" $ Path[Path.Length - 1].X $ ","
            $ Path[Path.Length - 1].Y $ "," $ Path[Path.Length - 1].Z;
        if (bStepPass)
        {
            Trial.Trace.StepOutcome = "verified";
            Evidence = DescribeRouteSource(Evidence, 'sweep_stop_step');
        }
        else
            Evidence = DescribeRouteSource(Evidence, 'sweep_stop_local');
    }
    return bLocalFound;
}

/** Require a positive danger in this sample and a danger on every ranked
 * path. A skipped probe, native failure, budget cutoff or controller veto
 * leaves at least one path unaccounted for and cannot justify waiting.
 */
function bool HasUnsafeSweep()
{
    return SweepSampled > 0 && !Trial.Trace.bIncomplete
        && Trial.Trace.Ranked == SweepProbed && SweepProbed == Trial.Trace.UnsafePaths
        && Trial.Trace.UnsafeEnds + Trial.Trace.UnsafePaths > 0;
}

/** Only an untried, positively valued short approach can use spare probes. */
function bool HasSweepSteps()
{
    return (Trial.Trace.StepOutcome == "held" || Trial.Trace.StepOutcome == "detour")
        && Trial.Trace.Steps.Length > 0;
}

/** Emit one combined per-soldier summary, even after deferred checks.
 * Verified describes the planner. The outer outcome includes controller vetoes.
 */
function string DescribeSweepTrial()
{
    local string Detail;

    Detail = Trial.Query;
    if (Trial.Trace.Outcome == "")
        return Detail;
    Detail = Detail @ "sweep_local_sampled=" $ SweepSampled
        @ "sweep_local_probes=" $ SweepProbed @ "sweep_local_outcome=" $ Trial.LocalReason
        @ "sweep_short_sampled=" $ Trial.Trace.Tiles.Length @ "sweep_short_probes=" $ Trial.Trace.Probes
        @ "sweep_short_outcome=" $ Trial.Trace.Outcome;
    if (SweepSampled > 0)
        Detail = Detail @ Trial.Trace.EndpointSummary;
    if (Trial.Trace.StepOutcome != "")
        Detail = Detail @ "sweep_step=" $ Trial.Trace.StepOutcome;
    return Detail;
}

/** Existing bounded movement search. Optional deferred prefix outputs retain a qualified
 * Unknown alternative for the controller's endpoint-specific veto; score is its original
 * adjusted value, never a second-blue ticket. Outputs are cleared at entry and when
 * the prefix itself is returned. Evidence follows the exact path through each
 * fallback, not the most recently evaluated path. FailedSweepGoal and its
 * reason identify a rejected native pursuit for the controller's stop check.
 * The optional blocked endpoints
 * are the current unit's ordinary turn visits, not soft route memory. No new
 * searches on controller rejection. MoveDiagnostic records only checks that
 * actually ran, and distinguishes discarded prefixes from retained fallbacks.
 * The controller retains its existing bounded NoPlan marker policy.
 * PreparationRank/Stage/Score are fresh scalar observations of already
 * performed #140 first-blue checks, never a second candidate or permission
 * to move. The witness belongs to this UnitState; callers supply its ID.
 * BudgetPreparation outputs retain at most one already-built, locally skipped
 * first-blue path for the controller's optional final preparation comparison.
 * They never enter this method's ordinary ranking. BudgetPreparationObservation
 * is initialized by the caller once per decision and kept across soldiers. */
static function bool ChooseMove(XComGameState_Unit UnitState,
    out array<TTile> Path, out float Score,
    optional out int RemainingConcealmentChecks,
    optional out int RemainingCoverChecks,
    optional int BerserkerFocusTargetID, optional bool bBerserkerFocusGoal,
    optional int RangedFocusTargetID, optional bool bRangedFocusGoal,
    optional out array<StateObjectReference> ContactUnits,
    optional out array<StateObjectReference> ContactInteractives,
    optional bool bContactSnapshotComplete,
    optional string ContactSnapshotReason,
    optional out int RemainingContactDetectors,
    optional out int RemainingContactTiles,
    optional out int RemainingContactLOS,
    optional APX_RouteTempo RouteTempo, optional int CurrentTurn,
    optional bool bActivePatrolPreparation, optional bool bRecentContact,
    optional out TTile SelectedRouteGoal, optional out int iAcceptedRoutine,
    optional out int iFirstBlueClear, optional out int RemainingTempoCoverChecks,
    optional out int iEmergencyRoute, optional out string MoveDiagnostic,
    optional bool bPreservePatrolContactBudget,
    optional out array<TTile> DeferredBudgetPrefix, optional out float DeferredBudgetScore,
    optional out string SelectedContactEvidence, optional out string DeferredContactEvidence,
    optional const out array<TTile> RoutineBlockedEndpoints,
    optional out int PreparationRank, optional out string PreparationStage,
    optional out float PreparationScore,
    optional bool bCollectBudgetPreparation, optional out array<TTile> BudgetPreparationPath,
    optional out float BudgetPreparationScore, optional out TTile BudgetPreparationGoal,
    optional APX_ExplosiveCoverKnowledge ExplosionSnapshot,
    optional out string BudgetPreparationObservation, optional out array<TTile> FailedSweepGoal,
    optional out string FailedSweepReason, optional APX_RepeatGrenadeRisk PairRisk,
    optional APX_AidExposure PullView, optional APX_PairOpening PairOpening,
    optional APX_ContactEnvelope TileMap)
{
    local XGUnit UnitVisualizer;
    local XComGameState_EvacZone RouteEvacZone;
    local array<TTile> ReadyExplosionBounds;
    local array<TTile> Tiles, CandidatePath, RiskyRoute, LocalFallbackPath, MemoryFallbackPath;
    local array<LocalRouteCandidate> LocalCandidates;
    local array<TTile> RallyPositions;
    local float InitialStretch, InitialSpacing, RallyValue, EscapeWeight;
    local bool bStretchesPrefix;
    local bool bPricePull;
    local float BaseOrigin, BaseEnd;
    local LocalRouteCandidate LocalCandidate;
    local AvailableAction ReadyObjectiveAction;
    local int ReadyObjectiveTarget;
    local float ReadyObjectiveScore;
    local array<StateObjectReference> VisibleEnemies;
    local array<float> MeleeThreatReaches;
    local array<float> ThreatWeights;
    local TTile GoalTile, Tile, ClosestTile;
    local MissionGoal Goal;
    local bool bCombatGoal, bSafe, bRequireSupport, bRoutineRoute, bSabotageRush;
    local string WoundedMoveEvidence;
    local APX_WoundedShots WoundedShots;
    local bool bConcealmentUrgent, bCoverUrgent, bUsedLocalFallback;
    local bool bTempoCandidate, bSecondBlue, bSingleBlue, bStealthRisk;
    local bool bBestBlueFullyClear, bTempoCurrentPathSafe, bMemoryFallbackFirstClear;
    local bool bObserveBudgetPreparation, bDeferBudgetPrefix, bBudgetCaptureEligible, bBudgetSlotTaken;
    local name BudgetCaptureOutcome;
    local string ConcealmentRiskReason, ContactReason;
    local int ContactStatus;
    local bool bInspectContact, bPrioritizeRoutineContact, bLimitLocalExposure;
    local int FieldBand;
    local bool bSeekGreen, bNoisyPrefix;
    local int RevealedContactSlot;
    local string CurrentContactEvidence, RiskyContactEvidence, BestContactEvidence;
    local string LocalContactEvidence, MemoryContactEvidence;
    local int Index, PathIndex, SampleIndex, SampleCount;
    local float StandingCoverRisk, CoverRisk, RiskyRouteCoverRisk, LocalFallbackCoverRisk, RiskyRouteScore;
    local float CurrentScore, CandidateScore, BestScore, CurrentRisk, CandidateRisk, PathCost, StartSupport, BestRisk;
    local float BestAttackNow, BestAttackAfterMove, HealthFraction;
    local float LocalFallbackScore, LocalFallbackRisk;
    local float MemoryPenalty, MemoryFallbackScore, MemoryFallbackRank, MemoryCandidateScore;
    local string GoalSource, SweepFallbackReason, SweepQueryDiagnostic;
    local int EndpointRejected, GainRejected, NativePathRejected, UnsafePathRejected, LaterRejected;
    local bool bPrefixFound, bPrefixAttempted;
    local int PreparationUnitID;
    local float PrefixClearScore, LocalPreparationValue;
    local TTile EmptyPreparationGoal;

    FailedSweepGoal.Length = 0;
    FailedSweepReason = "";
    BudgetPreparationPath.Length = 0;
    BudgetPreparationScore = 0.0;
    BudgetPreparationGoal = EmptyPreparationGoal;
    PreparationRank = 0;
    PreparationStage = "";
    PreparationScore = 0.0;
    PreparationUnitID = 0;
    Path.Length = 0;
    Score = 0;
    DeferredBudgetPrefix.Length = 0;
    DeferredBudgetScore = 0.0;
    SelectedContactEvidence = "";
    DeferredContactEvidence = "";
    MoveDiagnostic = "reason=no_legal_move";
    iAcceptedRoutine = 0;
    iFirstBlueClear = 0;
    iEmergencyRoute = 0;
    if (!HasLegalMove(UnitState))
        return false;
    if (!FindGoal(UnitState, Goal, VisibleEnemies,
        BerserkerFocusTargetID, bBerserkerFocusGoal,
        RangedFocusTargetID, bRangedFocusGoal, GoalSource))
    {
        MoveDiagnostic = "reason=no_goal goal=" $ GoalSource
            @ "known=" $ VisibleEnemies.Length @ "immediate=" $ string(Goal.bImmediateThreats);
        return false;
    }
    MoveDiagnostic = "goal=" $ GoalSource @ "known=" $ VisibleEnemies.Length
        @ "immediate=" $ string(Goal.bImmediateThreats);
    GoalTile = Goal.Tile;
    SelectedRouteGoal = GoalTile;
    bSabotageRush = Goal.bBerserkerSabotageGoal
        && UnitState.NumActionPoints() >= 2;
    // For this one sabotage challenge, even a nearby enemy does not turn
    // the bomb emplacement into a combat-position destination. Threat risk
    // is still scored; emergency/attack actions still compete independently.
    bCombatGoal = RequiresCombatMovement(Goal.bCombat, Goal.bImmediateThreats,
        ShouldEvacuate(UnitState));
    // The last AP retains combat reposition/attack-opportunity checks. A
    // mission approach needs another AP left for the native bomb interaction.
    if (bSabotageRush)
        bCombatGoal = false; // Do not score a bomb approach as a firing flank.
    RouteEvacZone = class'XComGameState_EvacZone'.static.GetEvacZone(eTeam_XCom);
    if (EmergencyRouteRevisitAllowed(RouteEvacZone != none
        && ShouldEvacuate(UnitState) && GoalTile == RouteEvacZone.CenterLocation,
        HasActiveMissionDeadline(), bCombatGoal, Goal.bCombat))
        iEmergencyRoute = 1;
    bRequireSupport = !ShouldEvacuate(UnitState);
    // Keep rescue, danger, timers and bomb objective ahead of optional stealth.
    bConcealmentUrgent = class'APX_ConcealmentPlanner'.static.ConcealmentIsUrgent(
        UnitState.IsConcealed(), !bRequireSupport, HasActiveMissionDeadline(),
        HasBleedingSquadmate(UnitState), Goal.bBerserkerSabotageGoal);
    bCoverUrgent = ShouldEvacuate(UnitState) || HasBleedingSquadmate(UnitState)
        || HasActiveMissionDeadline() || Goal.bBerserkerSabotageGoal;
    if (bCoverUrgent || iEmergencyRoute != 0)
        TileMap = none;
    // #87 only influences routine travel. It must never displace a native
    // rescue, timer, X4 plant/relay, combat reposition or hazard escape.
    bInspectContact = !bCoverUrgent && !Goal.bImmediateThreats
        && !bCombatGoal && !Goal.bBerserkerSabotageGoal;
    bPrioritizeRoutineContact = bInspectContact && bContactSnapshotComplete
        && !bPreservePatrolContactBudget && !bRecentContact;
    // Exact current-state checks, not next-turn corridor certification.
    // Never spend the last AP on routine tempo when any urgent gameplay,
    // recent contact, or a genuinely staged/armed patrol ambush exists.
    bTempoCandidate = RouteTempo != none
        && class'APX_RouteTempo'.static.IsRoutineTempoContext(
            class'APX_RouteTempo'.default.EnableSequentialBlue,
            class'APX_FullIntel'.default.EnableFullIntel,
            bContactSnapshotComplete, bInspectContact, bCoverUrgent,
            bActivePatrolPreparation, bRecentContact,
            class'APX_HazardKnowledge'.static.NeedsPoisonEscape(UnitState));
    // Reserving an AP for an already AVAILABLE objective interaction is
    // more important than making another speculative blue advance.
    if (bTempoCandidate && ChooseInteraction(UnitState,
        ReadyObjectiveAction, ReadyObjectiveTarget, ReadyObjectiveScore))
        bTempoCandidate = false;
    if (RouteTempo != none && bInspectContact)
        RouteTempo.SetGoal(UnitState.ObjectID, GoalTile);
    bSecondBlue = bTempoCandidate
        && RouteTempo.HasFirstBlueTicket(UnitState.ObjectID, GoalTile,
            UnitState.TileLocation, CurrentTurn)
        && class'APX_RouteTempo'.static.CanUseSecondBlue(
            true, class'APX_FullIntel'.default.EnableFullIntel,
            true, true, bActivePatrolPreparation, bRecentContact,
            bCoverUrgent || Goal.bImmediateThreats, HasLegalMove(UnitState),
            UnitState.NumActionPoints(), UnitState.NumActionPointsForMoving());
    // Sequential blue is two REAL native actions, never a 2*Mobility dash.
    bSingleBlue = bTempoCandidate && !bSecondBlue
        && UnitState.NumActionPoints() >= 2
        && UnitState.NumActionPoints('standard') >= 2
        && UnitState.NumActionPointsForMoving() >= 2;
    if (bSingleBlue && bPrioritizeRoutineContact && GoalSource == "map_objective"
        && TileMap != none && iEmergencyRoute == 0)
    {
        TileMap.BeginTeamComparison();
        CollectRallyPositions(UnitState, RallyPositions);
        InitialStretch = SquadStretch(UnitState.TileLocation, RallyPositions);
        InitialSpacing = SquadPositionScore(UnitState, UnitState.TileLocation);
        MoveDiagnostic = MoveDiagnostic @ "squad_stretch=" $ InitialStretch;
    }
    StartSupport = NearestSupportDistance(UnitState, UnitState.TileLocation);
    bRoutineRoute = bSabotageRush || bSecondBlue
        || CanUseRoutineRoute(Goal.bImmediateThreats,
            ShouldEvacuate(UnitState), UnitState.NumActionPoints());
    // A known but distant enemy does not remove the reserve-AP travel rule.
    if (!Goal.bImmediateThreats && !bRoutineRoute)
    {
        MoveDiagnostic = MoveDiagnostic @ "reason=reserve_ap_gate";
        return false;
    }
    UnitVisualizer = XGUnit(UnitState.GetVisualizer());
    if (UnitVisualizer == none || UnitVisualizer.m_kReachableTilesCache == none)
    {
        MoveDiagnostic = MoveDiagnostic @ "reason=missing_reachable_cache";
        return false;
    }

    UnitVisualizer.m_kReachableTilesCache.UpdateTileCacheIfNeeded();
    // Urgent actions keep their existing route choices. A ready explosion is a
    // landing hazard; existing fire, poison and route checks still inspect steps.
    if (!bCoverUrgent && !class'APX_HazardKnowledge'.static.NeedsPoisonEscape(UnitState))
        class'APX_ExplosiveCoverKnowledge'.static.ReadDecisionExplosionBounds(
            UnitState, ReadyExplosionBounds, ExplosionSnapshot);
    StandingCoverRisk = 0.0;
    if (!bCoverUrgent && UnitState.GetMyTemplate().bCanTakeCover
        && !class'APX_HazardKnowledge'.static.NeedsPoisonEscape(UnitState))
        StandingCoverRisk = class'APX_ExplosiveCoverKnowledge'.static.StandingRisk(
            UnitState, VisibleEnemies, ExplosionSnapshot);
    if (StandingCoverRisk > 0.0)
        MoveDiagnostic = MoveDiagnostic @ "blast_origin_risk=" $ StandingCoverRisk
            @ "blast_unit=" $ UnitState.ObjectID @ "blast_origin_ready="
            $ string(class'APX_ExplosiveCoverKnowledge'.static.IsInReadyExplosionBounds(
                UnitState.TileLocation, ReadyExplosionBounds));
    // One movement-search snapshot for the early A* endpoint and later local
    // fallback. No re-scan per candidate tile.
    GetMeleeThreatReaches(UnitState, VisibleEnemies, MeleeThreatReaches);
    GetThreatWeights(UnitState, VisibleEnemies, ThreatWeights);
    // Prefer the same native route on successive objective moves. A fallback
    // only after greedy failure would oscillate back toward a wall on the next
    // action whenever the necessary detour initially increases direct distance.
    bPrefixAttempted = bRoutineRoute && (!bCombatGoal || class'APX_FullIntel'.default.EnableFullIntel);
    if (bPrefixAttempted && ChooseRoutePrefix(UnitState, UnitVisualizer, GoalTile, Path, bCombatGoal,
            (bInspectContact ? RouteTempo : none), CurrentTurn, bInspectContact))
    {
        bPrefixFound = true;
        Score = ScoreRouteAdvance(SquadPositionScore(UnitState, UnitState.TileLocation),
            SquadPositionScore(UnitState, Path[Path.Length - 1]));
        if (RoutineEndpointBlocked(Path[Path.Length - 1], RoutineBlockedEndpoints,
            bPrioritizeRoutineContact, iEmergencyRoute))
        {
            // This ordinary prefix cannot pass the current-turn endpoint gate.
            // Do not spend contact work or preserve it as a fallback.
            MoveDiagnostic = MoveDiagnostic @ "prefix_outcome=hard_endpoint_rejected prefix_exposure=not_checked";
            Path.Length = 0;
        }
        else if (class'APX_ExplosiveCoverKnowledge'.static.IsInReadyExplosionBounds(
            Path[Path.Length - 1], ReadyExplosionBounds))
        {
            MoveDiagnostic = MoveDiagnostic @ "prefix_outcome=ready_explosion_endpoint prefix_exposure=not_checked";
            Path.Length = 0;
        }
        else if (bSabotageRush)
        {
            Score = ScoreBerserkerObjectivePath(UnitState, Path, VisibleEnemies,
                GoalTile, Goal.BerserkerSabotageGoalSource);
            if (Score <= -9999.0)
            {
                MoveDiagnostic = MoveDiagnostic @ "prefix_outcome=sabotage_score_rejected prefix_exposure=not_checked";
                Path.Length = 0; // Try the existing tactical route fallback.
            }
            else
            {
                MoveDiagnostic = MoveDiagnostic @ "prefix_outcome=accepted prefix_exposure=not_checked";
                SelectedContactEvidence = DescribeRouteSource("", 'sabotage_prefix');
                return true;
            }
        }
        else
        {
            // Unlike the native A* endpoint path, the local candidates below
            // already pay ExposureRisk. Apply the same threat estimate here.
            CurrentRisk = ExposureRisk(UnitState, UnitState.TileLocation,
                VisibleEnemies, MeleeThreatReaches, ThreatWeights);
            CandidateRisk = ExposureRisk(UnitState, Path[Path.Length - 1],
                VisibleEnemies, MeleeThreatReaches, ThreatWeights);
            MoveDiagnostic = MoveDiagnostic @ "prefix_exposure=checked"
                @ "prefix_risk_before=" $ CurrentRisk @ "prefix_risk_after=" $ CandidateRisk;
            // ChooseRescueMove scores advances for a specific patient separately.
            // A bleeding squadmate alone does not make this objective route urgent.
            if (!RoutineRouteExposureAllowed(CurrentRisk, CandidateRisk,
                ShouldEvacuate(UnitState) || HasActiveMissionDeadline()))
            {
                // Never retain a dangerous early route as a fallback.
                MoveDiagnostic = MoveDiagnostic @ "prefix_outcome=exposure_rejected";
                Path.Length = 0;
            }
            else
            {
                Score = ApplyConstructiveSoftPenalty(Score,
                    FMax(0.0, CandidateRisk - CurrentRisk) * 0.6);
                FieldBand = 0;
                bNoisyPrefix = bInspectContact && UnitState.IsConcealed()
                    && class'APX_DoorCrossing'.static.CrossingRisk(UnitState, Path) > 0;
                if (bInspectContact && TileMap != none)
                    FieldBand = TileMap.PlanningBand(Path);
                // Keep a lone widening route in reserve while looking for a compact alternative.
                bStretchesPrefix = RallyPositions.Length > 0
                    && SquadStretch(Path[Path.Length - 1], RallyPositions) >= InitialStretch + 1.5;
                CoverRisk = 0.0;
                if (!bCoverUrgent && UnitState.GetMyTemplate().bCanTakeCover)
                    CoverRisk = class'APX_ExplosiveCoverKnowledge'.static.InspectRiskAtTile(
                        UnitState, Path[Path.Length - 1], VisibleEnemies, RemainingCoverChecks, ExplosionSnapshot);
                Score += FMax(0.0, StandingCoverRisk - CoverRisk);
                bObserveBudgetPreparation = false;
                if (bInspectContact)
                {
                    ContactStatus = class'APX_ContactEnvelope'.static.AssessRoute(
                        UnitState, Path, ContactUnits, ContactInteractives,
                        bContactSnapshotComplete, ContactSnapshotReason, 0,
                        RemainingContactDetectors, RemainingContactTiles,
                        RemainingContactLOS, ContactReason, !bPreservePatrolContactBudget, RevealedContactSlot);
                    CurrentContactEvidence = class'APX_ContactEnvelope'.static.DescribeRouteContact(
                        ContactStatus, ContactReason, RemainingContactDetectors,
                        RemainingContactTiles, RemainingContactLOS) @ "opening_slot=" $ RevealedContactSlot;
                    if (bSingleBlue)
                        class'APX_PreContactPoison'.static.NotePreparationBudget(
                            PreparationRank, PreparationUnitID, PreparationStage, PreparationScore,
                            UnitState.ObjectID, ContactStatus, ContactReason);
                    bObserveBudgetPreparation = ShouldObserveBudgetPreparation(
                        BudgetPreparationObservation, bSingleBlue, ContactStatus, ContactReason);
                    PrefixClearScore = Score;
                    Score = ApplyConstructiveSoftPenalty(Score,
                        class'APX_ContactEnvelope'.static.PathStatusPenalty(ContactStatus));
                }
                bTempoCurrentPathSafe = false;
                if ((bSecondBlue || bSingleBlue) && ContactStatus == 0)
                    bTempoCurrentPathSafe = BlueRouteExposureSafe(UnitState, Path,
                        VisibleEnemies, MeleeThreatReaches, ThreatWeights, CurrentRisk)
                        && BlueRouteExplosiveSafe(UnitState, Path,
                            VisibleEnemies, RemainingTempoCoverChecks, ExplosionSnapshot);
                if (bSecondBlue && (ContactStatus != 0 || FieldBand != 0 || bNoisyPrefix || CoverRisk > 0.0
                    || !bTempoCurrentPathSafe))
                {
                    // Do not rescue a last-AP fast continuation from Unknown
                    // or Caution via a historical soft-penalty fallback.
                    MoveDiagnostic = MoveDiagnostic @ "prefix_outcome=second_blue_gate_rejected"
                        @ "prefix_contact_status=" $ ContactStatus @ "prefix_cover_risk=" $ CoverRisk;
                    if (ContactStatus == 0)
                        MoveDiagnostic = MoveDiagnostic @ "prefix_full_blue_safe=" $ string(bTempoCurrentPathSafe);
                    else
                        MoveDiagnostic = MoveDiagnostic @ "prefix_full_blue_safe=not_checked";
                    Path.Length = 0;
                }
                else if (bInspectContact && (ContactStatus == 1 || FieldBand > 0 || bNoisyPrefix || bStretchesPrefix))
                {
                    // Confirmed contact is less attractive than a verified
                    // safe local alternative; it remains a legal fallback.
                    RiskyRoute = Path;
                    // A yellow prefix already passed the current route checks.
                    // Keep it unless a fully checked safer path can replace it.
                    bSeekGreen = ContactStatus == 0 && (FieldBand == 1 || bStretchesPrefix);
                    RiskyContactEvidence = CurrentContactEvidence;
                    RiskyRouteScore = Score;
                    if (ContactStatus == 0 && TileMap != none)
                        RiskyRouteScore = TileMap.RankField(FieldBand, Score, 3.0, ContactStatus);
                    if (bNoisyPrefix && ContactStatus == 0 && FieldBand == 0)
                        RiskyRouteScore = ApplyConstructiveSoftPenalty(Score,
                            class'APX_ConcealmentPlanner'.default.ConcealmentRiskPenalty);
                    // Contact caution does not erase independently observed
                    // explosive cover risk when this route is unavoidable.
                    RiskyRouteCoverRisk = CoverRisk;
                    MoveDiagnostic = MoveDiagnostic @ "prefix_outcome=retained_contact_fallback";
                    Path.Length = 0;
                }
                else if (CoverRisk > 0.0)
                {
                    if (bObserveBudgetPreparation)
                        BudgetPreparationObservation = DescribeBudgetPreparationCapture(
                            'prefix', UnitState.ObjectID, Path.Length, 'risk_rejected');
                    // Reconsider a car-side exposed endpoint; keep a bounded
                    // fallback if every legal approach runs through this cover.
                    RiskyRoute = Path;
                    RiskyContactEvidence = CurrentContactEvidence;
                    RiskyRouteScore = Score;
                    RiskyRouteCoverRisk = CoverRisk;
                    MoveDiagnostic = MoveDiagnostic @ "prefix_outcome=retained_cover_fallback";
                    Path.Length = 0;
                }
                else if (!bConcealmentUrgent
                    && class'APX_ConcealmentPlanner'.static.InspectPathRisk(
                        UnitState, Path, ConcealmentRiskReason, RemainingConcealmentChecks))
                {
                    if (bObserveBudgetPreparation)
                        BudgetPreparationObservation = DescribeBudgetPreparationCapture(
                            'prefix', UnitState.ObjectID, Path.Length, 'risk_rejected');
                    RiskyRoute = Path;
                    RiskyContactEvidence = CurrentContactEvidence;
                    RiskyRouteScore = Score;
                    MoveDiagnostic = MoveDiagnostic @ "prefix_outcome=retained_concealment_fallback";
                    Path.Length = 0;
                }
                else
                {
                    MemoryPenalty = 0.0;
                    if (RouteTempo != none && bInspectContact)
                        MemoryPenalty = RouteTempo.PenaltyFor(
                            UnitState.ObjectID, GoalTile,
                            Path[Path.Length - 1], CurrentTurn);
                    bDeferBudgetPrefix = bInspectContact && ContactStatus < 0
                        && (ContactReason == "detector_pair_budget"
                            || (bPrioritizeRoutineContact && ContactReason == "decision_budget"
                                && RemainingContactTiles < Path.Length - 1))
                        && !bSecondBlue;
                    bBudgetCaptureEligible = bDeferBudgetPrefix
                        && CanRetainBudgetPreparation(bCollectBudgetPreparation, bSingleBlue,
                            bPrioritizeRoutineContact, Path.Length, ContactStatus, ContactReason,
                            RemainingContactTiles, RemainingContactDetectors, RemainingContactLOS);
                    if (bObserveBudgetPreparation)
                    {
                        BudgetCaptureOutcome = BudgetPreparationCaptureOutcome(false, false,
                            bCollectBudgetPreparation, bBudgetCaptureEligible, bBudgetCaptureEligible);
                        BudgetPreparationObservation = DescribeBudgetPreparationCapture(
                            'prefix', UnitState.ObjectID, Path.Length, BudgetCaptureOutcome);
                    }
                    if (bDeferBudgetPrefix)
                    {
                        // A skipped but otherwise qualified prefix must not hide a
                        // shorter finishable route. Keep its original fallback score.
                        DeferredBudgetPrefix = Path;
                        DeferredBudgetScore = Score;
                        DeferredContactEvidence = DescribeRouteSource(CurrentContactEvidence, 'deferred_prefix');
                        if (MemoryPenalty > 0.0)
                            DeferredBudgetScore = FMax(8.0, Score - MemoryPenalty);
                        // This path has passed the original prefix, support,
                        // exposure, endpoint and concealment gates. Save the
                        // ordinary Clear score, not the Unknown penalty.
                        if (bBudgetCaptureEligible)
                        {
                            BudgetPreparationPath = Path;
                            BudgetPreparationScore = PrefixClearScore;
                            if (MemoryPenalty > 0.0)
                                BudgetPreparationScore = FMax(8.0, PrefixClearScore - MemoryPenalty);
                            BudgetPreparationGoal = GoalTile;
                        }
                        MoveDiagnostic = MoveDiagnostic @ "prefix_outcome=retained_budget_prefix";
                        Path.Length = 0;
                    }
                    else if (MemoryPenalty > 0.0 && !bSecondBlue)
                    {
                        MemoryFallbackPath = Path;
                        MemoryContactEvidence = DescribeRouteSource(CurrentContactEvidence, 'prefix_memory_fallback');
                        // It remains useful when this is the *only* legal
                        // return; a soft penalty must not induce StatusNoPlan.
                        MemoryFallbackRank = Score - MemoryPenalty;
                        MemoryFallbackScore = FMax(8.0, Score - MemoryPenalty);
                        bMemoryFallbackFirstClear = bSingleBlue
                            && ContactStatus == 0 && bTempoCurrentPathSafe;
                        MoveDiagnostic = MoveDiagnostic @ "prefix_outcome=retained_memory_fallback";
                        Path.Length = 0;
                    }
                    else
                    {
                        iAcceptedRoutine = bInspectContact ? 1 : 0;
                        iFirstBlueClear = (bSingleBlue && ContactStatus == 0
                            && bTempoCurrentPathSafe) ? 1 : 0;
                        if (bSecondBlue)
                            `log("Sequential blue second-leg|unit=" $ UnitState.ObjectID
                                $ "|goal_x=" $ GoalTile.X
                                $ "|goal_y=" $ GoalTile.Y
                                $ "|source=native_blue_clear", true, 'AutoplayXCom2');
                        SelectedContactEvidence = DescribeRouteSource(CurrentContactEvidence, 'prefix');
                        MoveDiagnostic = MoveDiagnostic @ "prefix_outcome=accepted";
                        if (bSingleBlue && bInspectContact)
                            class'APX_PreContactPoison'.static.NotePreparationTrace(
                                PreparationRank, PreparationUnitID, PreparationStage, PreparationScore,
                                1, UnitState.ObjectID, "prefix_early_return");
                        return true;
                    }
                }
            }
        }
    }
    // Blue moves preserve an action for combat, interactions or overwatch.
    UnitVisualizer.m_kReachableTilesCache.GetAllPathableTiles(Tiles, UnitVisualizer.GetMobility());
    ClosestTile = UnitVisualizer.m_kReachableTilesCache.GetClosestReachableDestination(GoalTile);
    // Make sure the closest destination participates even with bounded sampling.
    Tiles.InsertItem(0, ClosestTile);
    SampleCount = Min(Tiles.Length, Clamp(default.MaxCandidateTiles, 1, 512));
    if (bSingleBlue && bInspectContact && SampleCount < Tiles.Length)
        class'APX_PreContactPoison'.static.NotePreparationTrace(
            PreparationRank, PreparationUnitID, PreparationStage, PreparationScore,
            1, UnitState.ObjectID, "sample_limit");
    CurrentRisk = ExposureRisk(UnitState, UnitState.TileLocation, VisibleEnemies, MeleeThreatReaches, ThreatWeights);
    if (bCombatGoal && iEmergencyRoute == 0 && !bSabotageRush && !bCoverUrgent && !bActivePatrolPreparation
        && !HasActiveMissionDeadline() && !ShouldEvacuate(UnitState) && !HasBleedingSquadmate(UnitState)
        && !class'APX_HazardKnowledge'.static.NeedsPoisonEscape(UnitState))
        EscapeWeight = class'APX_ChainRisk'.static.EscapeWeight(UnitState, VisibleEnemies, MeleeThreatReaches);
    bPricePull = bCombatGoal && PullView != none && iEmergencyRoute == 0 && !bCoverUrgent
        && !UnitState.IsConcealed() && !class'APX_HazardKnowledge'.static.NeedsPoisonEscape(UnitState)
        && PullView.BeginMovement(UnitState, true);
    if (bPricePull)
    {
        BaseOrigin = CurrentRisk;
        CurrentRisk = PullView.MovementRisk(UnitState, UnitState.TileLocation, BaseOrigin);
    }
    CurrentScore = PositionScore(UnitState, UnitState.TileLocation, GoalTile,
        bCombatGoal, VisibleEnemies, MeleeThreatReaches, ThreatWeights, CurrentRisk);
    // Only a verified reduction may justify a sideways step. Keep the
    // unpenalized progress threshold for the last-resort route.
    LocalFallbackScore = CurrentScore + FMax(1.0, default.MinimumPositionGain);
    CurrentScore -= StandingCoverRisk;
    BestScore = CurrentScore + FMax(1.0, default.MinimumPositionGain);
    HealthFraction = UnitState.GetCurrentStat(eStat_HP) / FMax(1.0, UnitState.GetMaxStat(eStat_HP));
    // Apply the low-health band used by the objective risk policy to routine travel.
    // Keep legal exits from a hazardous origin, including a harmful poison cloud.
    bLimitLocalExposure = bInspectContact && HealthFraction < 0.35
        && !class'APX_HazardKnowledge'.static.HasBlockingHazard(UnitState, UnitState.TileLocation);
    BestRisk = CurrentRisk;

    // Include the closest goal tile and distribute the remaining samples over
    // the entire native list, even when tile count is just above the budget.
    for (SampleIndex = 0; SampleIndex < SampleCount; ++SampleIndex)
    {
        Index = 0;
        if (SampleIndex > 0 && SampleCount > 1)
            Index = 1 + ((SampleIndex - 1) * (Tiles.Length - 2)) / Max(1, SampleCount - 2);
        Tile = Tiles[Index];
        PathCost = UnitVisualizer.m_kReachableTilesCache.GetPathCostToTile(Tile);
        if (TileDistance(Tile, UnitState.TileLocation) < 1
            || class'APX_HazardKnowledge'.static.HasBlockingHazard(UnitState, Tile)
            || (bCombatGoal && !IsKnownCombatTile(Tile))
            || (bCombatGoal && !IsSupportedCombatDestination(UnitState, Tile))
            || PathCost < 0.0 || PathCost > UnitVisualizer.GetMobility()
            || (bRequireSupport && !IsSupportedAdvanceDestination(StartSupport,
                NearestSupportDistance(UnitState, Tile))))
        {
            ++EndpointRejected;
            continue;
        }
        CandidateRisk = ExposureRisk(UnitState, Tile, VisibleEnemies, MeleeThreatReaches, ThreatWeights);
        // A rejected objective prefix must not reappear through the local
        // fallback without the same health/risk veto.
        if (bSabotageRush && !IsBerserkerObjectiveRiskAllowed(
            HealthFraction, CurrentRisk, CandidateRisk))
        {
            ++GainRejected;
            continue;
        }
        if (bPricePull)
        {
            BaseEnd = CandidateRisk;
            CandidateRisk = PullView.MovementRisk(UnitState, Tile, BaseEnd);
        }
        CandidateScore = PositionScore(UnitState, Tile, GoalTile, bCombatGoal,
            VisibleEnemies, MeleeThreatReaches, ThreatWeights, CandidateRisk);
        if (Goal.bRangedFocusGoal && !bSabotageRush)
            CandidateScore += class'APX_RevealedFocus'.static.FocusPositionBonus(
                TileDistance(UnitState.TileLocation, GoalTile),
                TileDistance(Tile, GoalTile));
        if (Goal.bSweepControlSourceGoal && !bSabotageRush)
            CandidateScore += SweepControlSourceProgressBonus(true,
                TileDistance(UnitState.TileLocation, GoalTile),
                TileDistance(Tile, GoalTile), UnitState.NumActionPoints(),
                CurrentRisk, CandidateRisk);
        // Small travel cost breaks equivalent-position ties and reduces churn.
        CandidateScore -= PathCost * 0.25;
        if (bCombatGoal && !IsUsefulReposition(CandidateScore - CurrentScore,
            CurrentRisk, CandidateRisk, UnitState.NumActionPoints(), default.MinimumPositionGain))
        {
            if (bPricePull && IsUsefulReposition(CandidateScore - CurrentScore
                + (CandidateRisk - BaseEnd) - (CurrentRisk - BaseOrigin),
                BaseOrigin, BaseEnd, UnitState.NumActionPoints(), default.MinimumPositionGain))
                PullView.NoteRejected(Tile);
            ++GainRejected;
            continue;
        }
        // Prefer an actual retreat over a sideways step only among useful
        // samples. Later route, blast, contact and final order checks still apply.
        if (EscapeWeight > 0.0 && CandidateRisk < CurrentRisk
            && class'APX_ChainRisk'.static.OutsideReach(Tile, VisibleEnemies, MeleeThreatReaches)
            && !`XWORLD.TileHasFloorThatIsDestructible(Tile)
            && class'APX_ExplosiveCoverKnowledge'.static.PossibleBlastSource(UnitState, Tile, ExplosionSnapshot) == 0)
            CandidateScore += EscapeWeight;
        // Filter the controller's per-unit hard revisit veto before ranking.
        // Urgent moves and active patrols keep their existing exceptions.
        if (RoutineEndpointBlocked(Tile, RoutineBlockedEndpoints,
            bPrioritizeRoutineContact, iEmergencyRoute))
        {
            ++EndpointRejected;
            continue;
        }
        // All local fallback slots draw from these qualified samples.
        if (bLimitLocalExposure && !RoutineRouteExposureAllowed(CurrentRisk, CandidateRisk, false))
        {
            ++GainRejected;
            continue;
        }
        // ClosestTile was inserted first and can also occur in the native list.
        // Deduplicate only the prioritized sample list, before either copy
        // could spend the shared route work; keep original sampling and order.
        if (bPrioritizeRoutineContact && HasRoutineLocalDestination(LocalCandidates, Tile))
            continue;
        if (RallyPositions.Length > 0
            && SquadStretch(Tile, RallyPositions) >= InitialStretch + 1.5)
        {
            if (bStretchesPrefix)
                continue;
            if (CandidateScore > BestScore)
                CandidateScore = BestScore + (CandidateScore - BestScore) * 0.35;
        }
        LocalCandidate.bRally = false;
        if (InitialStretch >= 1.5 && CandidateRisk <= CurrentRisk && CandidateScore <= BestScore)
        {
            RallyValue = RallyGain(UnitState, Tile, RallyPositions, InitialStretch, InitialSpacing);
            if (RallyValue > 0.0)
            {
                CandidateScore = CurrentScore + RallyValue;
                LocalCandidate.bRally = true;
            }
        }
        LocalCandidate.Destination = Tile;
        LocalCandidate.PositionValue = CandidateScore;
        LocalCandidate.Risk = CandidateRisk;
        LocalCandidates.AddItem(LocalCandidate);
    }
    if (bPrioritizeRoutineContact)
        PrioritizeRoutineLocalCandidates(LocalCandidates);

    // All endpoint checks were read-only and use the same decision snapshot.
    // The following native path, hazard and support checks still decide legality.
    foreach LocalCandidates(LocalCandidate)
    {
        Tile = LocalCandidate.Destination;
        CandidateScore = LocalCandidate.PositionValue;
        CandidateRisk = LocalCandidate.Risk;
        if (CandidateScore <= BestScore)
        {
            if (bSingleBlue && bInspectContact)
                class'APX_PreContactPoison'.static.NotePreparationTrace(
                    PreparationRank, PreparationUnitID, PreparationStage, PreparationScore,
                    1, UnitState.ObjectID, "gain_prefilter");
            ++GainRejected;
            continue;
        }

        CandidatePath.Length = 0;
        if (!UnitVisualizer.m_kReachableTilesCache.BuildPathToTile(Tile, CandidatePath)
            || CandidatePath.Length < 2
            || ((LocalCandidate.bRally || bLimitLocalExposure || (bCombatGoal && bPricePull)) && CandidatePath[CandidatePath.Length - 1] != Tile))
        {
            ++NativePathRejected;
            continue;
        }
        // Recheck the actual native endpoint too, not just the requested sample.
        if (RoutineEndpointBlocked(CandidatePath[CandidatePath.Length - 1],
            RoutineBlockedEndpoints, bPrioritizeRoutineContact, iEmergencyRoute)
            || class'APX_ExplosiveCoverKnowledge'.static.IsInReadyExplosionBounds(
                CandidatePath[CandidatePath.Length - 1], ReadyExplosionBounds))
        {
            ++EndpointRejected;
            continue;
        }
        bSafe = true;
        // Check the entire route, not just its endpoint; allow leaving a burning start tile.
        for (PathIndex = 1; PathIndex < CandidatePath.Length; ++PathIndex)
        {
            if (class'APX_HazardKnowledge'.static.HasBlockingHazard(UnitState, CandidatePath[PathIndex])
                || (bCombatGoal && !IsKnownCombatTile(CandidatePath[PathIndex]))
                || (bCombatGoal && !class'APX_FullIntel'.static.CanPlanAtTile(
                    UnitState, CandidatePath[PathIndex]))
                || (bRequireSupport && !IsSupportedAdvanceStep(StartSupport,
                    NearestSupportDistance(UnitState, CandidatePath[PathIndex]))))
            {
                bSafe = false;
                break;
            }
        }
        if (!bSafe)
            ++UnsafePathRejected;
        if (bSafe)
        {
            // Retain a memory-penalized ordinary return through every soft
            // cost below, including for revealed units that cannot use cover.
            // A last-AP second blue never receives this permissive fallback.
            MemoryPenalty = 0.0;
            if (RouteTempo != none && bInspectContact)
                MemoryPenalty = RouteTempo.PenaltyFor(
                    UnitState.ObjectID, GoalTile, Tile, CurrentTurn);
            if (bInspectContact)
            {
                ContactStatus = class'APX_ContactEnvelope'.static.AssessRoute(
                    UnitState, CandidatePath, ContactUnits, ContactInteractives,
                    bContactSnapshotComplete, ContactSnapshotReason, 0,
                    RemainingContactDetectors, RemainingContactTiles,
                    RemainingContactLOS, ContactReason, !bPreservePatrolContactBudget, RevealedContactSlot);
                CurrentContactEvidence = class'APX_ContactEnvelope'.static.DescribeRouteContact(
                    ContactStatus, ContactReason, RemainingContactDetectors,
                    RemainingContactTiles, RemainingContactLOS) @ "opening_slot=" $ RevealedContactSlot;
                if (bSingleBlue)
                    class'APX_PreContactPoison'.static.NotePreparationBudget(
                        PreparationRank, PreparationUnitID, PreparationStage, PreparationScore,
                        UnitState.ObjectID, ContactStatus, ContactReason);
                CandidateScore -= class'APX_ContactEnvelope'.static.PathStatusPenalty(
                    ContactStatus);
                if (bSecondBlue && ContactStatus != 0)
                    continue;
            }
            if (!bCoverUrgent && UnitState.IsConcealed()
                && (bSecondBlue || bNoisyPrefix || LocalCandidate.bRally)
                && class'APX_DoorCrossing'.static.CrossingRisk(UnitState, CandidatePath) != 0)
                continue;
            if (TileMap != none)
            {
                FieldBand = TileMap.PlanningBand(CandidatePath);
                if ((bSecondBlue && FieldBand != 0)
                    || (bSeekGreen && (FieldBand != 0 || ContactStatus != 0)))
                    continue;
                CandidateScore = TileMap.RankField(FieldBand, CandidateScore,
                    CurrentScore + FMax(1.0, default.MinimumPositionGain), ContactStatus);
                // Revealed units without cover skip the later stealth and cover
                // comparisons. A weaker adjusted route cannot replace a winner.
                if (Path.Length > 1 && CandidateScore <= BestScore)
                    continue;
            }
            bTempoCurrentPathSafe = false;
            if ((bSecondBlue || bSingleBlue) && ContactStatus == 0)
                bTempoCurrentPathSafe = BlueRouteExposureSafe(UnitState,
                    CandidatePath, VisibleEnemies, MeleeThreatReaches,
                    ThreatWeights, CurrentRisk)
                    && BlueRouteExplosiveSafe(UnitState, CandidatePath,
                        VisibleEnemies, RemainingTempoCoverChecks, ExplosionSnapshot);
            if (bSecondBlue && !bTempoCurrentPathSafe)
                continue;
            if (LocalCandidate.bRally && (!bTempoCurrentPathSafe || FieldBand != 0
                || ContactStatus != 0 || MemoryPenalty > 0.0))
                continue;
            // Preserve one real, legal local move BEFORE soft cover/stealth
            // penalties, including in revealed missions such as GasStation.
            // Otherwise the only path could be discarded and the squad idle.
            if (!bSecondBlue && !LocalCandidate.bRally
                && (!bConcealmentUrgent
                || (!bCoverUrgent && UnitState.GetMyTemplate().bCanTakeCover))
                && CandidateScore > LocalFallbackScore)
            {
                LocalFallbackPath = CandidatePath;
                LocalFallbackScore = CandidateScore;
                LocalFallbackRisk = CandidateRisk;
                LocalContactEvidence = CurrentContactEvidence;
                LocalFallbackCoverRisk = 0.0;
            }
            // #10: rank alternate endpoints with expiring penalty, but
            // preserve the legal path as a non-blocking fallback first.
            CandidateScore -= MemoryPenalty;
            // Save cover risk before either soft cost can discard the normal
            // candidate. The retained fallback must not assume uninspected
            // scenery is safe; all soldiers share the caller's finite budget.
            CoverRisk = 0.0;
            if (!bCoverUrgent && UnitState.GetMyTemplate().bCanTakeCover)
            {
                CoverRisk = class'APX_ExplosiveCoverKnowledge'.static.InspectRiskAtTile(
                    UnitState, CandidatePath[CandidatePath.Length - 1], VisibleEnemies,
                    RemainingCoverChecks, ExplosionSnapshot);
                if (LocalFallbackPath.Length > 1
                    && LocalFallbackPath[LocalFallbackPath.Length - 1] == CandidatePath[CandidatePath.Length - 1])
                    LocalFallbackCoverRisk = CoverRisk;
            }
            bStealthRisk = false;
            if (!bConcealmentUrgent)
            {
                bStealthRisk = class'APX_ConcealmentPlanner'.static.InspectPathRisk(
                    UnitState, CandidatePath, ConcealmentRiskReason,
                    RemainingConcealmentChecks);
                if (bSecondBlue && bStealthRisk)
                    continue;
                CandidateScore -= class'APX_ConcealmentPlanner'.static.RouteConcealmentPenalty(
                    UnitState.IsConcealed(), bStealthRisk, false,
                    class'APX_ConcealmentPlanner'.default.ConcealmentRiskPenalty);
            }
            // A locally skipped path can compete for the single retry at its
            // rank after the known costs. Ordinary movement still pays Unknown.
            // An earlier retained prefix or local path keeps the retry slot.
            bBudgetSlotTaken = BudgetPreparationPath.Length > 0;
            bBudgetCaptureEligible = bInspectContact && !bBudgetSlotTaken
                && CoverRisk <= 0.0 && !bStealthRisk
                && CanRetainBudgetPreparation(bCollectBudgetPreparation, bSingleBlue,
                    bPrioritizeRoutineContact, CandidatePath.Length, ContactStatus, ContactReason,
                    RemainingContactTiles, RemainingContactDetectors, RemainingContactLOS);
            if (bBudgetCaptureEligible)
            {
                LocalPreparationValue = CandidateScore - CoverRisk
                    + class'APX_ContactEnvelope'.static.PathStatusPenalty(ContactStatus);
                if (LocalPreparationValue > BestScore)
                {
                    BudgetPreparationPath = CandidatePath;
                    BudgetPreparationScore = ScoreOrdinaryRouteCandidate(LocalPreparationValue - CurrentScore);
                    BudgetPreparationGoal = GoalTile;
                }
            }
            if (bInspectContact && ShouldObserveBudgetPreparation(
                BudgetPreparationObservation, bSingleBlue, ContactStatus, ContactReason))
            {
                BudgetCaptureOutcome = BudgetPreparationCaptureOutcome(bBudgetSlotTaken,
                    CoverRisk > 0.0 || bStealthRisk, bCollectBudgetPreparation,
                    bBudgetCaptureEligible, BudgetPreparationPath.Length > 0);
                BudgetPreparationObservation = DescribeBudgetPreparationCapture(
                    'local', UnitState.ObjectID, CandidatePath.Length, BudgetCaptureOutcome);
            }
            if (!bConcealmentUrgent && MemoryPenalty <= 0.0 && CandidateScore <= BestScore)
                continue;
            // Explosive scenery remains dangerous AFTER concealment is lost.
            // Rescue, deadlines and Berserker sabotage remain exceptions.
            if (!bCoverUrgent && UnitState.GetMyTemplate().bCanTakeCover)
            {
                CandidateScore -= CoverRisk;
                if (MemoryPenalty <= 0.0 && CandidateScore <= BestScore)
                    continue;
            }
            if (LocalCandidate.bRally && (bStealthRisk || CoverRisk > 0.0))
                continue;
            if (bSecondBlue && CoverRisk > 0.0)
                continue;
            // Compare only qualified, fully assessed alternatives against a
            // budget-skipped prefix; uncertain or weaker local routes cannot
            // displace its original legal fallback.
            if (DeferredBudgetPrefix.Length > 1
                && (ContactStatus != 0 || CoverRisk > 0.0 || bStealthRisk
                    || CandidateScore <= BestScore
                    || ScoreOrdinaryRouteCandidate(CandidateScore - CurrentScore) <= DeferredBudgetScore))
            {
                // #168: this distinct first-blue alternative already passed the
                // native route, exposure, explosion and soft-risk checks. It
                // lost only to the retained prefix's ordinary rank (ties
                // included). Observe that loss without another native query.
                if (bSingleBlue && bInspectContact && ContactStatus == 0
                    && bTempoCurrentPathSafe && CoverRisk <= 0.0 && !bStealthRisk
                    && CandidateScore > BestScore
                    && CandidatePath[CandidatePath.Length - 1]
                        != DeferredBudgetPrefix[DeferredBudgetPrefix.Length - 1])
                    class'APX_PreContactPoison'.static.NotePreparationTrace(
                        PreparationRank, PreparationUnitID, PreparationStage, PreparationScore,
                        3, UnitState.ObjectID, "deferred_prefix_outscored",
                        ScoreOrdinaryRouteCandidate(CandidateScore - CurrentScore));
                continue;
            }
            if (!bSecondBlue && MemoryPenalty > 0.0)
            {
                // Compare full costs before applying the floor, so equally
                // floored returns still prefer the less risky alternative.
                MemoryCandidateScore = ScoreOrdinaryRouteCandidate(
                    CandidateScore - CurrentScore);
                if (MemoryFallbackPath.Length < 2 || MemoryCandidateScore > MemoryFallbackRank)
                {
                    if (bMemoryFallbackFirstClear && MemoryFallbackPath.Length > 1
                        && MemoryFallbackPath[MemoryFallbackPath.Length - 1] != CandidatePath[CandidatePath.Length - 1])
                        class'APX_PreContactPoison'.static.NotePreparationTrace(
                            PreparationRank, PreparationUnitID, PreparationStage, PreparationScore,
                            3, UnitState.ObjectID, "memory_rank_replaced", MemoryFallbackScore);
                    MemoryFallbackPath = CandidatePath;
                    MemoryContactEvidence = DescribeRouteSource(CurrentContactEvidence, 'local_memory_fallback');
                    MemoryFallbackRank = MemoryCandidateScore;
                    MemoryFallbackScore = ScoreOrdinaryRouteCandidate(
                        CandidateScore - CurrentScore, true);
                    bMemoryFallbackFirstClear = bSingleBlue && ContactStatus == 0
                        && CoverRisk <= 0.0 && !bStealthRisk && bTempoCurrentPathSafe;
                }
            }
            // Memory-penalized units pass this AFTER every soft cost, even
            // when neither cover nor stealth applies. Preserve the prior
            // no-memory policy; necessary returns remain in the fallback.
            if (MemoryPenalty > 0.0 && CandidateScore <= BestScore)
                continue;
            // Priority order is optimistic. Do not replace an already retained
            // better path with a lower post-contact value in no-cover missions.
            if (bPrioritizeRoutineContact && Path.Length > 1 && CandidateScore <= BestScore)
                continue;
            // This previous winner already passed every normal local gate,
            // including the same first-blue checks used for its returned ticket.
            if (bSingleBlue && bBestBlueFullyClear && Path.Length > 1
                && Path[Path.Length - 1] != CandidatePath[CandidatePath.Length - 1])
                class'APX_PreContactPoison'.static.NotePreparationTrace(
                    PreparationRank, PreparationUnitID, PreparationStage, PreparationScore,
                    3, UnitState.ObjectID, "local_rank_replaced",
                    ScoreOrdinaryRouteCandidate(BestScore - CurrentScore));
            BestScore = CandidateScore;
            BestRisk = CandidateRisk;
            BestContactEvidence = CurrentContactEvidence;
            if (LocalCandidate.bRally)
                BestContactEvidence = BestContactEvidence @ "formation=rally";
            bBestBlueFullyClear = !LocalCandidate.bRally && bInspectContact && ContactStatus == 0
                && CoverRisk <= 0.0 && !bStealthRisk
                && bTempoCurrentPathSafe;
            Path = CandidatePath;
        }
    }
    if (!bSecondBlue && Path.Length < 2 && DeferredBudgetPrefix.Length > 1)
    {
        Path = DeferredBudgetPrefix;
        Score = DeferredBudgetScore;
        DeferredBudgetPrefix.Length = 0; // Do not offer the same route twice.
        DeferredBudgetScore = 0.0;
        SelectedContactEvidence = DeferredContactEvidence;
        DeferredContactEvidence = "";
        iAcceptedRoutine = 1;
        iFirstBlueClear = 0;
        return true;
    }
    if (!bSecondBlue && Path.Length < 2 && RiskyRoute.Length > 1)
    {
        Path = RiskyRoute;
        // An unavoidable reveal is not a reason to remain indefinitely idle.
        Score = ApplyConstructiveSoftPenalty(RiskyRouteScore,
            class'APX_ConcealmentPlanner'.static.RouteConcealmentPenalty(
                UnitState.IsConcealed(), true, true,
                class'APX_ConcealmentPlanner'.default.ConcealmentRiskPenalty)
            + FMin(18.0, RiskyRouteCoverRisk));
        SelectedContactEvidence = DescribeRouteSource(RiskyContactEvidence, 'risk_prefix_fallback');
        return true;
    }
    if (!bSecondBlue && Path.Length < 2 && LocalFallbackPath.Length > 1)
    {
        Path = LocalFallbackPath;
        BestScore = LocalFallbackScore;
        // Credit only the relief retained by this emergency fallback.
        CurrentScore += FMin(StandingCoverRisk, LocalFallbackCoverRisk);
        BestRisk = LocalFallbackRisk;
        BestContactEvidence = LocalContactEvidence;
        bUsedLocalFallback = true;
    }
    if (Path.Length < 2 && MemoryFallbackPath.Length > 1)
    {
        Path = MemoryFallbackPath;
        Score = MemoryFallbackScore;
        SelectedContactEvidence = MemoryContactEvidence;
        iAcceptedRoutine = bInspectContact ? 1 : 0;
        iFirstBlueClear = bMemoryFallbackFirstClear ? 1 : 0;
        return true;
    }
    // Do not displace any qualified original-marker move or emergency fallback.
    // The alternate goal is considered only after the existing search failed.
    if (CanTryMapSweepFallback(GoalSource, bPrioritizeRoutineContact, bSingleBlue,
        Path.Length, DeferredBudgetPrefix.Length))
    {
        if (TryMapSweepFallback(UnitState, UnitVisualizer, VisibleEnemies,
            MeleeThreatReaches, ThreatWeights, ContactUnits, ContactInteractives,
            RoutineBlockedEndpoints, bContactSnapshotComplete, ContactSnapshotReason,
            RouteTempo, CurrentTurn, RemainingContactDetectors, RemainingContactTiles,
            RemainingContactLOS, RemainingTempoCoverChecks, RemainingConcealmentChecks,
            Path, Score, SelectedRouteGoal, SelectedContactEvidence, SweepFallbackReason, SweepQueryDiagnostic,
            ReadyExplosionBounds, FailedSweepGoal,, ExplosionSnapshot))
        {
            FailedSweepGoal.Length = 0;
            SelectedContactEvidence = DescribeRouteSource(SelectedContactEvidence, 'sweep_fallback');
            iAcceptedRoutine = 1;
            iFirstBlueClear = 0; // Do not spend the reserved AP on a new goal.
            return true;
        }
        if (FailedSweepGoal.Length == 1)
            FailedSweepReason = SweepFallbackReason;
        MoveDiagnostic = MoveDiagnostic @ "sweep_fallback=" $ SweepFallbackReason @ SweepQueryDiagnostic;
    }
    else if (GoalSource == "map_objective" && Path.Length < 2)
        MoveDiagnostic = MoveDiagnostic @ "sweep_fallback=not_qualified_first_blue sweep_query=not_checked";
    if (Path.Length < 2)
    {
        LaterRejected = SampleCount - EndpointRejected - GainRejected
            - NativePathRejected - UnsafePathRejected;
        if (!bPrefixFound)
        {
            if (bPrefixAttempted)
                MoveDiagnostic = MoveDiagnostic @ "prefix_outcome=no_prefix_returned prefix_exposure=not_checked";
            else
                MoveDiagnostic = MoveDiagnostic @ "prefix_outcome=not_checked prefix_exposure=not_checked";
        }
        MoveDiagnostic = MoveDiagnostic @ "reason=no_qualified_route"
            @ "prefix_found=" $ string(bPrefixFound) @ "samples=" $ SampleCount
            @ "endpoint_rejected=" $ EndpointRejected @ "gain_risk_rejected=" $ GainRejected
            @ "native_path_rejected=" $ NativePathRejected @ "unsafe_path_rejected=" $ UnsafePathRejected
            @ "later_rejected=" $ LaterRejected;
        return false;
    }

    if (bCombatGoal)
    {
        Score = ScoreCombatReposition(BestScore - CurrentScore, CurrentRisk, BestRisk,
            HealthFraction, UnitState.NumActionPoints());
        if (iEmergencyRoute == 0)
            WoundedShots = new class'APX_WoundedShots';
        GetMoveAttackOptions(UnitState, VisibleEnemies, BestAttackNow, BestAttackAfterMove, WoundedShots);
        if (HealthFraction < 0.5 && iEmergencyRoute == 0)
        {
            Score = class'APX_RepositionPlanner'.static.CompareWoundedMove(UnitState,
                Path[Path.Length - 1], VisibleEnemies, Score, CurrentRisk, BestRisk,
                BestAttackNow, BestAttackAfterMove, WoundedShots, WoundedMoveEvidence);
            if (PairOpening != none)
                PairOpening.NoteLine(UnitState, Path[Path.Length - 1], CurrentRisk - BestRisk,
                    BestAttackAfterMove, WoundedShots);
            if (WoundedMoveEvidence != "")
                MoveDiagnostic = MoveDiagnostic @ WoundedMoveEvidence;
        }
        else
        {
            Score -= MoveOpportunityPenalty(BestAttackNow, BestAttackAfterMove,
                HealthFraction, CurrentRisk - BestRisk);
            if (WoundedShots != none && BestAttackAfterMove > 0.0 && Score > 2.0
                && !bCoverUrgent && !UnitState.IsConcealed()
                && !class'APX_HazardKnowledge'.static.NeedsPoisonEscape(UnitState))
            {
                Score = WoundedShots.PriceSupport(UnitState, Path[Path.Length - 1], Score,
                    BestAttackAfterMove, CurrentRisk, BestRisk, WoundedMoveEvidence);
                if (WoundedMoveEvidence != "")
                    MoveDiagnostic = MoveDiagnostic @ WoundedMoveEvidence;
            }
        }
    }
    else
        Score = ScoreOrdinaryRouteCandidate(BestScore - CurrentScore);
    if (bCombatGoal && PairRisk != none && iEmergencyRoute == 0 && !bCoverUrgent
        && !bUsedLocalFallback && !UnitState.IsConcealed()
        && !class'APX_HazardKnowledge'.static.NeedsPoisonEscape(UnitState))
        Score = CompareRepeatGrenadeMove(PairRisk, UnitState, UnitVisualizer, Path, Score,
            BestAttackNow, BestAttackAfterMove, StartSupport, CurrentRisk, BestRisk,
            RemainingConcealmentChecks, RemainingTempoCoverChecks, ExplosionSnapshot, MoveDiagnostic);
    if (MemoryFallbackPath.Length > 1 && Score <= MemoryFallbackScore)
    {
        if (bSingleBlue && bBestBlueFullyClear && !bUsedLocalFallback && Path.Length > 1
            && Path[Path.Length - 1] != MemoryFallbackPath[MemoryFallbackPath.Length - 1])
            class'APX_PreContactPoison'.static.NotePreparationTrace(
                PreparationRank, PreparationUnitID, PreparationStage, PreparationScore,
                3, UnitState.ObjectID, "memory_fallback_won", Score);
        Path = MemoryFallbackPath;
        Score = MemoryFallbackScore;
        SelectedContactEvidence = MemoryContactEvidence;
        iAcceptedRoutine = bInspectContact ? 1 : 0;
        iFirstBlueClear = bMemoryFallbackFirstClear ? 1 : 0;
        return true;
    }
    if (bMemoryFallbackFirstClear && MemoryFallbackPath.Length > 1
        && Path.Length > 1 && Path[Path.Length - 1] != MemoryFallbackPath[MemoryFallbackPath.Length - 1])
        class'APX_PreContactPoison'.static.NotePreparationTrace(
            PreparationRank, PreparationUnitID, PreparationStage, PreparationScore,
            3, UnitState.ObjectID, "memory_fallback_outscored", MemoryFallbackScore);
    // Once all alternatives failed, allow necessary progress with the same
    // bounded unavoidable-reveal cost as the retained route prefix.
    if (bUsedLocalFallback)
    {
        Score = ApplyConstructiveSoftPenalty(Score,
            class'APX_ConcealmentPlanner'.static.RouteConcealmentPenalty(
                UnitState.IsConcealed(), true, true,
                class'APX_ConcealmentPlanner'.default.ConcealmentRiskPenalty)
            + FMin(18.0, LocalFallbackCoverRisk));
        SelectedContactEvidence = DescribeRouteSource(BestContactEvidence, 'local_fallback');
    }
    else
        SelectedContactEvidence = DescribeRouteSource(BestContactEvidence, 'local');
    iAcceptedRoutine = (bInspectContact && !bUsedLocalFallback) ? 1 : 0;
    iFirstBlueClear = (iAcceptedRoutine > 0 && bSingleBlue && bBestBlueFullyClear) ? 1 : 0;
    return true;
}
