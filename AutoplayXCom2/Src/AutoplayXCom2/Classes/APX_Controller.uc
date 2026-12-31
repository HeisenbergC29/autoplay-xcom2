// One runtime-only actor per tactical HUD. Never serialized into a campaign.
class APX_Controller extends Actor config(AutoplayXCom2)
    dependson(X2GameRuleset, XComGameState, XComGameStateContext_Ability,
        XComGameStateContext_TacticalGameRule);

var config name ToggleKey;
var config float DecisionInterval;
var config int MaxActionsPerTurn;
var config int MaxSameActionPerTurn;
var config bool AutoEndTurn;
var config bool AutoCompleteOwnedHacks;
var config bool ExploreUnseenMap;
var config bool AutoPlaceEvac;
var config bool UseExplosiveGrenades;
var config bool EnableMissionRecording;
var config bool RecordCandidateScores;
var config float RecordingInterval;
// Bounded, read-only diagnostic when a gameplay wait lasts too long.
var config float WaitHeartbeatFirstSeconds;
var config float WaitHeartbeatRepeatSeconds;
var config int ContactMemoryTurns;
var config float ContactSearchDistance;
var config bool CoordinateConcealedAmbush;

var localized string StatusOff;
var localized string StatusActive;
var localized string StatusWaiting;
var localized string StatusModal;
var localized string StatusGamePaused;
var localized string StatusHUDWaiting;
var localized string StatusInputBlocked;
var localized string StatusTargeting;
var localized string StatusDialog;
var localized string StatusNoPlan;
var localized string StatusRejected;
var localized string StatusLimit;
var localized string StatusUnavailable;

/** Results of the current SabotageTransmitter contact check. */
struct MeleeFocusResult
{
    var int FocusTargetID;
    var int NativeStrikeAttackerID;
    var bool bFocusedGoal;
    var bool bOpeningContact;
    var bool bNativeStrikeOnly;
};

/** Owned by one MakeDecision call. Never cache this snapshot on the controller.
 * Pass by reference so refreshes, rejection and recording all use the same selected order.
 */
struct DecisionDispatch
{
    // One winning action, plus its route and aim when applicable.
    var XComGameState_Unit BestUnit;
    var AvailableAction BestAction;
    var int BestTargetIndex;
    var int ScreenTargetID;
    var bool bOpeningDoor;
    var float BestScore;
    var bool bMove;
    var bool bArea;
    var string BestMovePlanner;
    var string BestMissionContactEvidence;
    var array<TTile> BestPath;
    var array<vector> BestLocations;
    var vector BestAim;

    // Active player, current history and competing mission priorities.
    var StateObjectReference PlayerRef;
    var XComGameState_Player PlayerState;
    var XComGameState_BattleData FocusBattle;
    var int FocusHistoryIndex;
    var int FocusTargetID;
    var int NativeStrikeAttackerID;
    var int RangedTargetID;
    var bool bFocusedGoal;
    var bool bNativeStrikeOnly;
    var bool bRangedFocusGoal;
    var bool bAnyReadyObjective;
    var bool bSquadUrgentHealAvailable;
    var int CivilianMargin;
    var APX_CivilianDelay CivilianDelay;
    var bool bCombatThreats;
    var bool bVisibleThreats;

    // Budgets left by the scan and the evidence they were computed against.
    var int RemainingContactLOS;
    var int RemainingContactTiles;
    var int RemainingRoutineContactChecks;
    var int RemainingConcealmentChecks;
    var int RemainingTempoCoverChecks;
    var array<StateObjectReference> ContactSnapshotUnits;
    var bool bContactSnapshotComplete;
    var array<StateObjectReference> DelayedThreatEnemies;
    var APX_ExplosiveCoverKnowledge ExplosionSnapshot;

    // Retained comparisons for this decision only.
    var APX_FireOrder FireOrder;
    var APX_TargetAlternative TargetReview;
    var APX_ConeSupport ConeTeam;
    var APX_AidExposure PullView;
    var APX_LastSoldier LastSoldier;
    var APX_ContactApproach Approach;
    var APX_AidTiming AidTiming;
    var APX_PairOpening PairOpening;
    var APX_SquadPlanner ContactOpening;
    var APX_RegenerationChoice RegenReview;
    var bool bObservedAid;
    var int PoisonExitOffers;
    var int PoisonExitUnitID;
    var float PoisonExitScore;

    // Movement, patrol and reserve bookkeeping for an accepted order.
    var int MobilityUnitID;
    var TTile MobilityDestination;
    var bool bSelectedRoute;
    var bool bSelectedFirstBlue;
    var int SelectedRouteUnitID;
    var TTile SelectedRouteDestination;
    var TTile BestRouteGoal;
    var bool bPreContactChoice;
    var bool bPatrolActive;
    var bool bPostOpeningCheck;
    var bool bPostOpeningCoverMove;
    var bool bSelectedPatrolMove;
    var bool bSelectedPatrolReaction;
    var int PatrolApproachUnitID;
    var TTile PatrolApproachDestination;
    var int PatrolReactionUnitID;
    var int PatrolReactionAbilityID;
    var bool bCoordinateOpening;
    var string AmbushOutcome;
    var bool bContactReactionSelected;
    var int ComparedRepeatArmID;
    var float RepeatGain;
    var bool bRoutineOverwatchContext;
    var bool bRoutineOverwatchHold;
    var bool bEntryDelay;
    var array<int> SweepRiskActors;
    var XComGameState_Unit SweepRecoveryUnit;
    var bool bSweepReserve;

    // Values produced or refreshed between validation and submission.
    var XComGameState_Ability Ability;
    var APX_OrderGuard OrderGuard;
    var XComGameStateContext_Ability SubmittedContext;
    var APX_ConeRetreat ConeReview;
    var bool bPairedFire;
    var bool bCheckApproach;
    var bool bPreparingRun;
    var bool bGrappling;
    var bool bPatrolArm;
    var bool bPatrolOpener;
    var int PatrolOrderHistory;
    var int ChosenTargetID;
    var string DispatchedContactEvidence;
    var bool bLeftWhileConcealed;
    var bool bSuccess;
};

struct ActionUse
{
    var int UnitID;
    var int AbilityID;
    var int TargetID;
    var int Count;
};

struct VisitedPosition
{
    var int UnitID;
    var TTile Tile;
    var bool bLeftWhileConcealed;
};

/** One soldier's own failed primary query and route memory key.
 * Kept only in MakeDecision locals, never across history frames.
 */
struct SweepRecoveryOption
{
    var XComGameState_Unit Soldier;
    var TTile FailedGoal;
    var TTile MarkerGoal;
    var string FirstReason;
};

/** Per-decision record of the endpoints already offered to one rescuer. */
struct CivilianRetryOption
{
    var XComGameState_Unit Soldier;
    var array<TTile> Tried;
    var float Distance;
};

struct RejectedAreaPlan
{
    var int UnitID;
    var int AbilityID;
    var int HistoryIndex;
    var int Attempts;
};

var private array<RejectedAreaPlan> RejectedAreaPlans;
// Index plus one. Do not retry a rejected environmental offer in an unchanged frame.
var private int RejectedEnvironmentFrame;
var private XComGameStateHistory AreaRejectionHistory;
var private int AreaRejectionPlayerID;
var private int AreaRejectionTurn;
var private int AreaRejectionLastHistory;
var private bool bAreaRejectionSaturated;

// Positions are copied only while the contact is visible. Never refresh a
// lost contact from its live (hidden) unit state.
struct RecentContact
{
    var int UnitID;
    var TTile LastSeenTile;
    var int LastSeenTurn;
};

/** Per-soldier estimates for one native path. Risk[0] is the origin.
 * A negative NewGroupStep means the group comparison was unavailable.
 */
struct ContactSearchInfo
{
    var array<float> Risk;
    var int NewGroupStep, DetectorID, RememberedID;
    var array<float> Scenery;
    var array<TTile> ReadyBounds;
    var int Ammo;
    var float Health;
    var bool bFragile;
    var bool bPressure;
};

/** Local to one ordinary opening. Each row represents one friendly
 * shooter and one bit per distinct contact in the same decision.
 */
struct OpeningReadiness
{
    var array<StateObjectReference> Threats;
    var array<int> Rows;
    var int Response, SupportID, AfterMoveAP, LostCost, ReserveCost;
    var bool bPartial, bFragileExposed;
};

/** Retain the native arm action and at most one qualified blue move from the
 * same soldier for the final ordinary Overwatch comparison.
 */
struct RoutineOverwatchPosition
{
    var int UnitID;
    var AvailableAction ArmAction;
    var int TargetIndex;
    var array<TTile> Path;
    var TTile RouteGoal;
    var string RouteEvidence;
    var float MoveScore;
};

/** Scratch data for one final comparison during contact loss. Negative
 * measurements are unknown. No predicted shot or second order is stored.
 */
struct SearchRefill
{
    var int Prior, ArmID, Ammo, Capacity, Cost, StandardLeft, Lane;
    var float Exposure, Value;
    var string Reason;
    var AvailableAction ReloadAction;
    var int ReloadIndex;
};

var private bool bEnabled;
var private bool bToggleWasDown;
var private float UntilDecision;
var private int LastTurn;
var private int ActionsThisTurn;
var private int MeaningfulActionsThisTurn;
var private bool bEndTurnRequested;
var private bool bEndTurnPending;
var private XComGameStateHistory EndTurnHistory;
var private int EndTurnPlayerID;
var private int EndTurnPlayerTurn;
var private int EndTurnBattleID;
var private int EndTurnStartStateIndex;
var private int EndTurnRequestHistory;
var private int EndTurnHistoryCursor;
var private float EndTurnWaitSeconds;
var private array<ActionUse> ActionUses;
var private array<VisitedPosition> VisitedPositions;
var private string Status;
var private name LastWaitReason;
var private string LastWaitDetails;
var private float WaitElapsedSeconds;
var private float NextWaitHeartbeatSeconds;
var private XComGameStateHistory WaitHeartbeatHistory;
var private int WaitHeartbeatStartState;
var private int WaitHeartbeatLastHistory;
var private int OwnedAbilityID;
var private int OwnedSourceID;
var private XComGameStateContext_Ability OwnedActionContext;
// Receipt for a single subsequent decision. Never store a projected order.
var private XComGameStateContext_Ability FireContext;
var private int FireHistory, FirePartner;
var private XComGameState RejectedFireFrame;
var private XComGameState RejectedContactFrame;
var private XComGameState RejectedSkillFrame;
var private UIHackingScreen OwnedHackScreen;
var private float HackScreenAge;
var private APX_ExplorationPlanner ExplorationPlanner;
var private APX_AreaAttackPlanner AreaPlanner;
var private APX_MissionRecorder MissionRecorder;
var private APX_HazardKnowledge DetonationHazards;
/** History epoch for the single delayed-threat snapshot shared by both rankings. */
var private int DetonationDecisionHistory;
var private XComGameStateHistory DetonationCaptureHistory;
var private XComGameState DetonationCaptureFrame;
/** One already proposed path per threatened unit, local to this controller.
 * This is a geometric witness until the native path is verified again.
 */
struct RetainedDetonationMove
{
    var int UnitID;
    var array<TTile> Path;
    var float OrdinaryScore;
};
var private array<RetainedDetonationMove> RetainedDetonationMoves;
/** Last Sweep recovery probe. Retain the committed frame across OFF and ON. */
var private APX_SweepReserve SweepReserve;
var private XComGameStateHistory SweepProbeHistory;
var private XComGameState SweepProbeFrame;
var private int SweepProbeIndex, SweepProbePlayerID;
/** A second decision in the same committed frame cannot renew spent civilian probes. */
/** First committed quota sample of the last observed local turn. */
var private XComGameStateHistory RescueHistory;
var private XComGameState RescueAnchor;
var private int RescueIndex, RescueTurn, RescuePlayer, RescueMarginAtStart, RescueLossRate;
var private XComGameStateHistory CivilianProbeHistory;
var private XComGameState CivilianProbeFrame;
var private int CivilianProbeIndex, CivilianProbePlayerID;
/** One friendly turn of observed common hits. Independent of recording. */
var private APX_RepeatGrenadeRisk RepeatRisk;
var private APX_PatrolAmbushPlanner PatrolAmbushPlanner;
var private APX_RouteTempo RouteTempo;
var private APX_RoutineOverwatchEvidence RoutineOverwatch;
/** A voluntary hold cannot repeatedly replace ordinary movement on consecutive turns. */
var private int RoutinePositionHoldPlayerID, RoutinePositionHoldTurn;
var private int EntryDelayOwner, EntryDelayTurn;
var private float UntilObservation;
var private array<RecentContact> RecentContacts;
/** Squad-wide permission to arm native reactions during the current decision. */
var private bool bSquadOverwatchSafe;
var private bool bContactHistoryInitialized;
var private int ContactHistoryCursor;
var private int AmbushPreparationActions;
/** One accepted persistent-AoE preparation per own turn. */
var private bool bPreContactPoisonPrepared;
/** One support action has been accepted for the current entry attempt. */
var private bool bRevealedContactPrepared;
// Only the accepted reaction consumes this scout/observer comparison.
var private int PreparedScout, PreparedObserver, PreparedOwner;
// One scoped contact for the Blood Killer Berserkers, not per-unit targets.
var private int BerserkerFocusGroupID;
var private XComGameStateHistory BerserkerFocusHistory;
var private int BerserkerFocusStartIndex;
var private int BerserkerFocusLastHistory;
var private int BerserkerFocusBattleID;
var private int BerserkerFocusPlayerID;
// Only one directly legal opening punch may receive the extra focus bonus
// per player turn; ordinary native actions are never suppressed.
var private int NativeOpeningStrikesThisTurn;
// Separate revealed-ranged contact; never reused by BerserkerMP sabotage.
var private int RangedFocusGroupID;
var private XComGameStateHistory RangedFocusHistory;
var private int RangedFocusStartIndex;
var private int RangedFocusBattleID;
var private int RangedFocusLastHistory;
var private int RangedFocusPlayerID;

static function bool MayRetryAreaPlan(int CurrentHistory, int RejectedHistory, int Attempts)
{
    // A changed state permits reconsideration, with a strict per-ability bound.
    return CurrentHistory > RejectedHistory && Attempts < 3;
}

function RefreshAreaRejectionScope(int PlayerID, int PlayerTurn)
{
    local int CurrentHistory;
    CurrentHistory = `XCOMHISTORY.GetCurrentHistoryIndex();
    if (AreaRejectionHistory != `XCOMHISTORY || AreaRejectionPlayerID != PlayerID
        || AreaRejectionTurn != PlayerTurn || CurrentHistory < AreaRejectionLastHistory)
    {
        RejectedAreaPlans.Length = 0;
        RejectedEnvironmentFrame = 0;
        bAreaRejectionSaturated = false;
        AreaRejectionHistory = `XCOMHISTORY;
        AreaRejectionPlayerID = PlayerID;
        AreaRejectionTurn = PlayerTurn;
    }
    AreaRejectionLastHistory = CurrentHistory;
}

function bool CanUseAreaPlan(XComGameState_Unit UnitState, AvailableAction Action)
{
    local int Index;
    if (UnitState == none || `XCOMHISTORY == none || bAreaRejectionSaturated)
        return false;
    for (Index = 0; Index < RejectedAreaPlans.Length; ++Index)
    {
        if (RejectedAreaPlans[Index].UnitID == UnitState.ObjectID
            && RejectedAreaPlans[Index].AbilityID == Action.AbilityObjectRef.ObjectID)
            return MayRetryAreaPlan(`XCOMHISTORY.GetCurrentHistoryIndex(),
                RejectedAreaPlans[Index].HistoryIndex, RejectedAreaPlans[Index].Attempts);
    }
    return true;
}

function RememberRejectedAreaPlan(XComGameState_Unit UnitState, AvailableAction Action)
{
    local RejectedAreaPlan Entry;
    local int Index;
    for (Index = 0; Index < RejectedAreaPlans.Length; ++Index)
    {
        if (RejectedAreaPlans[Index].UnitID == UnitState.ObjectID
            && RejectedAreaPlans[Index].AbilityID == Action.AbilityObjectRef.ObjectID)
        {
            RejectedAreaPlans[Index].HistoryIndex = `XCOMHISTORY.GetCurrentHistoryIndex();
            ++RejectedAreaPlans[Index].Attempts;
            return;
        }
    }
    // Extremely large/modded squads must still have a bounded rejection cache.
    if (RejectedAreaPlans.Length >= 128)
    {
        bAreaRejectionSaturated = true;
        return;
    }
    Entry.UnitID = UnitState.ObjectID;
    Entry.AbilityID = Action.AbilityObjectRef.ObjectID;
    Entry.HistoryIndex = `XCOMHISTORY.GetCurrentHistoryIndex();
    Entry.Attempts = 1;
    RejectedAreaPlans.AddItem(Entry);
}

static function bool IsContactFresh(int CurrentTurn, int SeenTurn, int MemoryTurns)
{
    return CurrentTurn >= SeenTurn && CurrentTurn - SeenTurn <= MemoryTurns;
}

/** Refresh squad-visible contacts and Overwatch safety before comparing any soldier's actions. */
function bool RefreshContacts(int PlayerID, int CurrentTurn)
{
    local XComGameState_Unit SourceUnit, Enemy;
    local array<StateObjectReference> VisibleEnemies;
    local StateObjectReference EnemyRef;
    local RecentContact Contact;
    local int Index;
    local bool bVisible, bFoundSource;

    bSquadOverwatchSafe = false;
    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', SourceUnit)
    {
        if (SourceUnit.GetAssociatedPlayerID() == PlayerID && SourceUnit.IsAlive()
            && SourceUnit.GetTeam() == eTeam_XCom && !SourceUnit.bRemovedFromPlay
            && SourceUnit.GetMyTemplate() != none && !SourceUnit.GetMyTemplate().bIsCosmetic)
        {
            bFoundSource = true;
            break;
        }
    }
    if (!bFoundSource)
        return false;
    // Distant known units are navigation knowledge, not active contact search.
    class'APX_MissionPlanner'.static.GetImmediateThreats(SourceUnit, VisibleEnemies);
    bSquadOverwatchSafe = !class'APX_CombatPlanner'.static.HasVisibleReclaimableReactionTarget(
        SourceUnit, VisibleEnemies);
    foreach VisibleEnemies(EnemyRef)
    {
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(EnemyRef.ObjectID));
        if (!class'APX_CombatPlanner'.static.IsVisibleHostile(SourceUnit, Enemy, VisibleEnemies))
            continue;
        bVisible = true;
        Index = RecentContacts.Find('UnitID', Enemy.ObjectID);
        if (Index == INDEX_NONE)
        {
            if (RecentContacts.Length >= 128)
                RecentContacts.Remove(0, 1);
            Contact.UnitID = Enemy.ObjectID;
            RecentContacts.AddItem(Contact);
            Index = RecentContacts.Length - 1;
        }
        RecentContacts[Index].LastSeenTile = Enemy.TileLocation;
        RecentContacts[Index].LastSeenTurn = CurrentTurn;
    }
    for (Index = RecentContacts.Length - 1; Index >= 0; --Index)
    {
        if (!IsContactFresh(CurrentTurn, RecentContacts[Index].LastSeenTurn,
            Clamp(ContactMemoryTurns, 0, 8)))
            RecentContacts.Remove(Index, 1);
    }
    return bVisible;
}

// Clear only deaths observed as the result of our own action against a known,
// visible target. Looking up lost enemies' CURRENT HP would reveal hidden state.
function PruneObservedDefeats(int PlayerID)
{
    local XComGameState HistoryFrame;
    local XComGameStateContext_Ability AbilityContext;
    local XComGameState_Unit SourceUnit, BeforeUnit, AfterUnit;
    local array<StateObjectReference> VisibleBefore, Targets;
    local StateObjectReference TargetRef;
    local int EndIndex, ContactIndex;

    if (!bContactHistoryInitialized || RecentContacts.Length == 0)
    {
        ContactHistoryCursor = `XCOMHISTORY.GetCurrentHistoryIndex();
        bContactHistoryInitialized = true;
        return;
    }
    EndIndex = Min(`XCOMHISTORY.GetCurrentHistoryIndex(), ContactHistoryCursor + 512);
    while (ContactHistoryCursor < EndIndex)
    {
        ++ContactHistoryCursor;
        HistoryFrame = `XCOMHISTORY.GetGameStateFromHistory(ContactHistoryCursor);
        if (HistoryFrame == none)
            continue;
        AbilityContext = XComGameStateContext_Ability(HistoryFrame.GetContext());
        if (AbilityContext == none
            || AbilityContext.InterruptionStatus == eInterruptionStatus_Interrupt)
            continue;
        SourceUnit = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(
            AbilityContext.InputContext.SourceObject.ObjectID, eReturnType_Reference, ContactHistoryCursor));
        if (SourceUnit == none || SourceUnit.GetAssociatedPlayerID() != PlayerID
            || SourceUnit.GetTeam() != eTeam_XCom)
            continue;
        VisibleBefore.Length = 0;
        class'X2TacticalVisibilityHelpers'.static.GetAllVisibleEnemiesForPlayer(
            PlayerID, VisibleBefore, ContactHistoryCursor - 1);
        Targets = AbilityContext.InputContext.MultiTargets;
        Targets.AddItem(AbilityContext.InputContext.PrimaryTarget);
        foreach Targets(TargetRef)
        {
            ContactIndex = RecentContacts.Find('UnitID', TargetRef.ObjectID);
            if (ContactIndex == INDEX_NONE
                || VisibleBefore.Find('ObjectID', TargetRef.ObjectID) == INDEX_NONE)
                continue;
            BeforeUnit = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(
                TargetRef.ObjectID, eReturnType_Reference, ContactHistoryCursor - 1));
            AfterUnit = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(
                TargetRef.ObjectID, eReturnType_Reference, ContactHistoryCursor));
            if (BeforeUnit != none && AfterUnit != none
                && BeforeUnit.IsAlive() && !AfterUnit.IsAlive())
            {
                RecentContacts.Remove(ContactIndex, 1);
                if (MissionRecorder != none)
                    MissionRecorder.Marker("contact_resolved", "unit=" $ TargetRef.ObjectID
                        @ "history=" $ ContactHistoryCursor);
            }
        }
    }
}

/** Build the short blue route to the nearest remembered position.
 * Keep at least one action point. Never refresh the goal through fog.
 */
function bool BuildContactSearchPath(XComGameState_Unit UnitState, XGUnit Visualizer,
    out array<TTile> Path, out TTile GoalTile)
{
    local int Index, BestIndex;
    local float Distance, BestDistance;
    local array<name> RemainingPoints;

    Path.Length = 0;
    if (UnitState.NumActionPoints() < 2 || UnitState.IsCivilian()
        || !class'APX_MissionPlanner'.static.HasLegalMove(UnitState)
        || !class'APX_MissionPlanner'.static.ActionPointsAfterBlueMove(UnitState, RemainingPoints)
        || RemainingPoints.Length == 0)
        return false;
    BestIndex = INDEX_NONE;
    BestDistance = 100000.0;
    for (Index = 0; Index < RecentContacts.Length; ++Index)
    {
        Distance = class'APX_MissionPlanner'.static.TileDistance(
            UnitState.TileLocation, RecentContacts[Index].LastSeenTile);
        if (Distance > 2.0 && Distance < BestDistance)
        {
            BestDistance = Distance;
            BestIndex = Index;
        }
    }
    if (BestIndex == INDEX_NONE)
        return false;
    GoalTile = RecentContacts[BestIndex].LastSeenTile;
    Visualizer.m_kReachableTilesCache.UpdateTileCacheIfNeeded();
    if (!class'APX_MissionPlanner'.static.ChooseRoutePrefix(UnitState, Visualizer, GoalTile, Path)
        || Path.Length < 2 || Path[0] != UnitState.TileLocation)
        return false;
    // Investigate the last observed position in short steps, preserving a
    // response. A lost contact is not permission to make a blind rooftop push.
    for (Index = 1; Index < Path.Length; ++Index)
    {
        if (class'APX_MissionPlanner'.static.TileDistance(UnitState.TileLocation, Path[Index])
            > FClamp(ContactSearchDistance, 1.0, 6.0)
            || Path[Index].Z > UnitState.TileLocation.Z + 1 || Index > 12)
        {
            Path.Remove(Index, Path.Length - Index);
            break;
        }
    }
    return Path.Length > 1;
}

/** Return the first tile index with new sight from a group outside the
 * recent observations. Zero means no positive sample, never a clear route.
 * The caller supplies filtered full-intel contacts from this decision only.
 */
function int NewSearchGroupStep(XComGameState_Unit Soldier, const out array<TTile> Path,
    const out array<StateObjectReference> Enemies, int HistoryIndex,
    out int RemainingChecks, out int RemainingLOS, out int DetectorID)
{
    local array<XComGameState_Unit> Detectors;
    local array<StateObjectReference> Visible;
    local array<int> Observed;
    local RecentContact Remembered;
    local XComGameState_Unit Detector;
    local int Step;

    DetectorID = 0;
    if (!class'APX_FullIntel'.default.EnableFullIntel || RecentContacts.Length == 0
        || !class'APX_ContactEnvelope'.static.HasRoutinePairBudget(
            Path.Length, Enemies.Length, RemainingChecks)
        || RemainingLOS < Path.Length * Enemies.Length)
        return -1;
    foreach RecentContacts(Remembered)
    {
        Observed.AddItem(Remembered.UnitID);
    }
    // Search runs only after the squad lost sight. Exclude every remembered
    // group by roster, including peers of contacts other than the nearest one.
    class'APX_ContactEnvelope'.static.CollectNewMeleeDetectors(Soldier, 0,
        Enemies, Visible, Observed, HistoryIndex, RemainingChecks, RemainingLOS, Detectors);
    for (Step = 1; Step < Path.Length; ++Step)
    {
        foreach Detectors(Detector)
        {
            if (RemainingChecks <= 0 || RemainingLOS <= 0)
                return -1;
            --RemainingChecks;
            if (class'APX_ContactEnvelope'.static.HasMeleeContactGeometry(
                Soldier, Detector, Path[Step], RemainingLOS))
            {
                DetectorID = Detector.ObjectID;
                return Step;
            }
        }
    }
    return 0;
}

/** Measure current exposure once per path tile against one bounded snapshot.
 * Reserve one potential LOS call per unit and tile for ExposureRisk. The group
 * probe uses only the remaining shared budget. Missing measurements stay empty.
 */
function ReadContactSearchRisk(XComGameState_Unit Soldier, TTile GoalTile, const out array<TTile> Path,
    const out array<StateObjectReference> KnownUnits, bool bComplete, int HistoryIndex,
    out int RemainingChecks, out int RemainingTiles, out int RemainingLOS, out ContactSearchInfo Info)
{
    local array<StateObjectReference> Enemies;
    local array<float> Reaches, Weights;
    local XComGameState_Item Weapon;
    local TTile Tile;
    local RecentContact Contact;
    local int Pairs;

    Info.Risk.Length = 0;
    Info.NewGroupStep = -1;
    Info.Ammo = -1;
    Info.Health = Soldier.GetCurrentStat(eStat_HP);
    Info.bFragile = class'APX_CombatPlanner'.static.IsFragileSearcher(Info.Health, Soldier.GetMaxStat(eStat_HP));
    Weapon = Soldier.GetItemInSlot(eInvSlot_PrimaryWeapon);
    if (Weapon != none && !Weapon.bRemoved && Weapon.OwnerStateObject.ObjectID == Soldier.ObjectID
        && X2WeaponTemplate(Weapon.GetMyTemplate()) != none && Weapon.GetClipSize() > 0
        && Weapon.Ammo >= 0 && Weapon.Ammo <= Weapon.GetClipSize())
        Info.Ammo = Weapon.Ammo;
    if (!bComplete || !class'APX_FullIntel'.default.EnableFullIntel || KnownUnits.Length > 64
        || Path.Length < 2 || Path.Length > 13 || RemainingTiles < Path.Length - 1)
        return;
    Enemies = KnownUnits;
    class'APX_MissionPlanner'.static.FilterLiveThreats(Soldier, Enemies);
    Pairs = Path.Length * Enemies.Length;
    if (Enemies.Length == 0 || Pairs > RemainingChecks || Pairs > RemainingLOS)
        return;
    RemainingTiles -= Path.Length - 1;
    RemainingChecks -= Pairs;
    RemainingLOS -= Pairs;
    class'APX_MissionPlanner'.static.GetMeleeThreatReaches(Soldier, Enemies, Reaches);
    class'APX_MissionPlanner'.static.GetThreatWeights(Soldier, Enemies, Weights);
    foreach Path(Tile)
    {
        Info.Risk.AddItem(class'APX_MissionPlanner'.static.ExposureRisk(Soldier, Tile, Enemies, Reaches, Weights));
    }
    foreach RecentContacts(Contact)
    {
        if (Contact.LastSeenTile == GoalTile && Enemies.Find('ObjectID', Contact.UnitID) != INDEX_NONE)
        {
            Info.RememberedID = Contact.UnitID;
            break;
        }
    }
    Info.NewGroupStep = NewSearchGroupStep(Soldier, Path, Enemies, HistoryIndex, RemainingChecks, RemainingLOS, Info.DetectorID);
}

/** Price exposure on the way and at the stop in search-score points.
 * Negative origin denotes missing exposure. Group evidence persists beyond
 * the first positive tile. Pressure reduces the cost of making progress.
 */
static function float SearchExposurePenalty(float Origin, float Peak, float Destination,
    int GroupStep, int Step, bool bFragile, bool bPressure)
{
    local float Penalty;

    Penalty = 3.0;
    if (Origin >= 0.0)
        Penalty = 0.12 * (FMax(0.0, Peak - Origin) + FMax(0.0, Destination - Origin))
            + FMin(4.0, 0.04 * Destination);
    if (!bFragile)
        Penalty *= 0.4;
    if (GroupStep > 0 && Step >= GroupStep)
        Penalty += 8.0;
    else if (GroupStep < 0)
        Penalty += 1.0;
    if (bPressure)
        Penalty *= 0.5;
    return Penalty;
}

/** Compare different searchers on the original 20-point scale. Keep one
 * possible route above the no-plan floor. Urgent progress competes with
 * reaction fire while a sufficiently risky move can still lose to a reload.
 */
static function float SearchOrderValue(float Penalty, int Ammo, bool bFragile, bool bPressure)
{
    if (bFragile)
        Penalty += 1.5;
    if (Ammo == 0)
        Penalty += 7.0;
    else if (Ammo == 1)
        Penalty += 2.0;
    // Compress high penalties without flattening different soldiers to the
    // same minimum score. A safer route can still displace a poor fallback.
    if (bPressure && Penalty > 10.0)
        return 6.0 + 4.0 / (1.0 + (Penalty - 10.0) * 0.25);
    if (Penalty > 12.0)
        return 3.0 + 5.0 / (1.0 + (Penalty - 12.0) * 0.15);
    return class'APX_MissionPlanner'.static.ApplyConstructiveSoftPenalty(20.0, Penalty);
}

/** A traversable tile may be occupied or unavailable as a stopping point.
 * Rebuild the native blue path and require the exact hazard-checked prefix,
 * support at the new stop and the controller's current-turn visit policy.
 */
function bool CanEndSearchPrefix(XComGameState_Unit Soldier, XGUnit Visualizer,
    const out array<TTile> Path, int Step, float Support)
{
    local TTile Destination;
    local array<TTile> Rebuilt;
    local float Cost;
    local int Index;

    Destination = Path[Step];
    if (Destination == Soldier.TileLocation || !Visualizer.m_kReachableTilesCache.IsTileReachable(Destination)
        || !class'APX_MissionPlanner'.static.IsSupportedAdvanceDestination(Support,
            class'APX_MissionPlanner'.static.NearestSupportDistance(Soldier, Destination)))
        return false;
    Cost = Visualizer.m_kReachableTilesCache.GetPathCostToTile(Destination);
    if (Cost < 0.0 || Cost > Visualizer.GetMobility()
        || !Visualizer.m_kReachableTilesCache.BuildPathToTile(Destination, Rebuilt)
        || Rebuilt.Length != Step + 1)
        return false;
    for (Index = 0; Index < Rebuilt.Length; ++Index)
    {
        if (Rebuilt[Index] != Path[Index])
            return false;
    }
    return CanUseMove(Soldier, Rebuilt);
}

/** A formation anchor need not have an action left. Look for an owned
 * partner with a usable lane to the SAME contact, within the support radius
 * of the proposed stop. A single positive witness suffices. Return its ID,
 * zero for no observed support or -1 for an incomplete sample.
 */
private function int ReadContactSupport(XComGameState_Unit Soldier, TTile Destination,
    int ContactID, const out array<TTile> ReadyBounds, out int RemainingLOS)
{
    local XComGameState_Unit Partner;
    local int Checked, Lane, Result, Scanned;

    Result = 0;
    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Partner)
    {
        ++Scanned;
        if (Scanned > 96)
            return -1;
        if (Partner == none || Partner.ObjectID == Soldier.ObjectID
            || !class'APX_SquadPlanner'.static.IsLocalSoldier(Partner, Soldier.GetAssociatedPlayerID())
            || Partner.bRemoved || !Partner.IsAbleToAct() || Partner.ActionPoints.Length == 0
            || class'APX_MissionPlanner'.static.TileDistance(Partner.TileLocation, Destination)
                > class'APX_MissionPlanner'.default.SquadSupportDistance
            || HasAmbushStationaryHazard(Partner)
            || class'APX_ExplosiveCoverKnowledge'.static.IsInReadyExplosionBounds(Partner.TileLocation, ReadyBounds))
            continue;
        if (Checked >= 6 || RemainingLOS <= 0)
            return -1;
        ++Checked;
        Lane = class'APX_PreContactPoison'.static.ContactResponse(
            Partner, Partner.TileLocation, ContactID, true, RemainingLOS);
        if (Lane > 0)
            return Partner.ObjectID;
        if (Lane < 0)
            Result = -1;
    }
    return Result;
}

/** Additional cost in search points. Health already scales exposure.
 * Only charge missing backup on a forecast opening, with no second cost
 * for the enemy's attack or the same explosive object. Zero is no proof
 * of a response. An incomplete read never earns a better score.
 */
static function float ContactReadinessCost(float Health, float Maximum, int Response,
    int SupportID, bool bOpening, bool bPressure)
{
    local float Cost;

    Cost = 0.0;
    if (Response <= 0)
        Cost = 1.5;
    if (bOpening && SupportID <= 0)
        Cost += 1.0 + 4.0 * (1.0 - FClamp(Health / FMax(1.0, Maximum), 0.0, 1.0));
    if (bPressure)
        Cost *= 0.5;
    return Cost;
}

/** Re-evaluate the selected prefix for this actor before squad comparison.
 * At most twelve shared LOS calls. An unknown focus cannot grant support.
 * No cache of actions, AP or geometry survives the current decision.
 */
private function float ReviewContactMover(XComGameState_Unit Soldier, TTile Destination,
    int ContactID, bool bOpening, bool bPressure, const out array<TTile> ReadyBounds,
    out int RemainingLOS, out string Detail)
{
    local int Initial, Budget, SupportID, Response, Points;
    local array<name> AfterMove;
    local float Health, Maximum, Cost;

    Health = Soldier.GetCurrentStat(eStat_HP);
    Maximum = Soldier.GetMaxStat(eStat_HP);
    SupportID = -1;
    Response = -1;
    Points = -1;
    if (class'APX_MissionPlanner'.static.ActionPointsAfterBlueMove(Soldier, AfterMove))
        Points = AfterMove.Length;
    if (ContactID > 0 && RemainingLOS > 0 && class'APX_FullIntel'.default.EnableFullIntel)
    {
        Initial = Min(12, RemainingLOS);
        Budget = Initial;
        if (Points > 0)
            Response = class'APX_PreContactPoison'.static.ContactResponse(
                Soldier, Destination, ContactID, false, Budget);
        SupportID = ReadContactSupport(Soldier, Destination, ContactID, ReadyBounds, Budget);
        RemainingLOS -= Initial - Budget;
    }
    Cost = ContactReadinessCost(Health, Maximum, Response, SupportID, bOpening, bPressure);
    Detail = "max_hp=" $ Maximum @ "after_move_ap=" $ Points @ "contact_id=" $ ContactID
        @ "opening_forecast=" $ string(bOpening) @ "response_lane=" $ Response
        @ "support_id=" $ SupportID @ "readiness_cost=" $ Cost;
    return Cost;
}

/** Largest simultaneous set of one shooter per threat. Descending masks
 * ensure one row is used at most once, even with multiple possible targets.
 * At most 16 masks, seven shooters and four choices per row.
 */
static function int MatchedOpeningShots(const out array<int> Rows, int ThreatCount)
{
    local array<int> Reachable;
    local int Lanes, Mask, Bit, Best;

    if (ThreatCount < 1 || ThreatCount > 4 || Rows.Length > 7)
        return 0;
    Reachable.Length = 1 << ThreatCount;
    Reachable[0] = 1;
    foreach Rows(Lanes)
    {
        for (Mask = Reachable.Length - 1; Mask >= 0; --Mask)
        {
            // Zero means unreachable. A reachable entry stores one plus
            // the number of assigned threats, so the empty set is valid.
            if (Reachable[Mask] == 0)
                continue;
            for (Bit = 1; Bit < Reachable.Length; Bit = Bit * 2)
            {
                if ((Mask & Bit) == 0 && (Lanes & Bit) != 0)
                {
                    Reachable[Mask | Bit] = Reachable[Mask] + 1;
                    Best = Max(Best, Reachable[Mask]);
                }
            }
        }
    }
    return Best;
}

/** Preserve the single-contact cost. Compare, rather than sum, the old
 * lack-of-backup cost and a deficit of independent primary responses.
 * Only positive exposure to an opening contact adds the fragile adjustment.
 */
static function float OpeningDeficitCost(float Existing, int ThreatCount, int Matched, bool bFragileExposed)
{
    local float Deficit;

    if (Matched >= ThreatCount || ThreatCount <= 0)
        return Existing;
    if (ThreatCount > 1)
        Deficit = 6.0 * float(ThreatCount - Matched);
    if (bFragileExposed)
        Deficit += 5.0;
    return FMax(Existing, FMin(18.0, Deficit));
}

/** The movement proposal must actually fit a single blue cost. A mover
 * unable to stay at the destination cannot be credited with covering fire.
 */
private function int OpeningMovePoints(XComGameState_Unit Soldier, const out array<TTile> Path,
    const out array<TTile> ReadyBounds)
{
    local XGUnit Visualizer;
    local TTile Origin, Destination;
    local array<name> Points;
    local float Limit, Damage;
    local int Centers, Coverage;

    Visualizer = XGUnit(Soldier.GetVisualizer());
    if (Visualizer == none || Visualizer.m_kReachableTilesCache == none || Path.Length < 2 || Path.Length > 64)
        return -1;
    Visualizer.m_kReachableTilesCache.GetCacheOriginAndMaxCost(Origin, Limit);
    Destination = Path[Path.Length - 1];
    if (Origin != Soldier.TileLocation || Origin != Path[0] || Limit <= 0.0
        || class'APX_MissionPlanner'.static.ReadDetonationPathAP(Visualizer.m_kReachableTilesCache,
            Path, FMin(Limit, Visualizer.GetMobility()), 1) != 1
        || !class'APX_MissionPlanner'.static.ActionPointsAfterBlueMove(Soldier, Points))
        return -1;
    if (class'APX_HazardKnowledge'.static.HasBlockingHazard(Soldier, Destination)
        || class'APX_ExplosiveCoverKnowledge'.static.IsInReadyExplosionBounds(Destination, ReadyBounds)
        || (DetonationHazards != none
            && (DetonationHazards.ReadDelayedRisk(Destination, Damage, Centers, Coverage) != 0.0 || Coverage <= 0)))
        return -1;
    return Points.Length;
}

/** An unmoved fragile soldier matters even with no AP, but only when
 * a sampled hostile can see their current position. Never assume that
 * every wounded member of a squad is exposed to a new group.
 */
private function CheckOpeningExposure(XComGameState_Unit Partner, out OpeningReadiness Review,
    out int RemainingChecks, out int RemainingLOS)
{
    local StateObjectReference Ref;
    local XComGameState_Unit Detector;

    if (Review.bFragileExposed || !class'APX_CombatPlanner'.static.IsFragileSearcher(
        Partner.GetCurrentStat(eStat_HP), Partner.GetMaxStat(eStat_HP)))
        return;
    foreach Review.Threats(Ref)
    {
        if (RemainingChecks <= 0 || RemainingLOS <= 0)
        {
            Review.bPartial = true;
            return;
        }
        --RemainingChecks;
        Detector = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
        if (Detector == none)
            Review.bPartial = true;
        else if (class'APX_ContactEnvelope'.static.HasMeleeContactGeometry(
            Partner, Detector, Partner.TileLocation, RemainingLOS))
        {
            Review.bFragileExposed = true;
            return;
        }
    }
}

/** Consider the mover after paying for the route, then up to six other
 * soldiers without moving them. Use weapon reach and sight, including
 * partners outside the local formation radius. No AP or item is modified.
 */
private function ReadOpeningResponses(XComGameState_Unit Soldier, const out array<TTile> Path,
    const out array<TTile> ReadyBounds, out OpeningReadiness Review,
    out int RemainingChecks, out int RemainingLOS)
{
    local XComGameState_Unit Partner;
    local array<int> Seen;
    local int Lanes, Scanned;

    Review.bFragileExposed = class'APX_CombatPlanner'.static.IsFragileSearcher(
        Soldier.GetCurrentStat(eStat_HP), Soldier.GetMaxStat(eStat_HP));
    Review.AfterMoveAP = OpeningMovePoints(Soldier, Path, ReadyBounds);
    if (Review.AfterMoveAP > 0)
        Lanes = class'APX_PreContactPoison'.static.OpeningShotLanes(
            Soldier, Path[Path.Length - 1], Review.Threats, false, RemainingLOS, Review.LostCost, Review.ReserveCost);
    if (Review.AfterMoveAP < 0 || Lanes < 0)
    {
        Review.Response = -1;
        Review.bPartial = true;
    }
    else
        Review.Response = Lanes & 1;
    if (Lanes > 0)
        Review.Rows.AddItem(Lanes);
    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Partner)
    {
        ++Scanned;
        if (Scanned > 96)
        {
            Review.bPartial = true;
            break;
        }
        if (Partner == none || Partner.ObjectID == Soldier.ObjectID || Partner.bRemoved
            || !class'APX_SquadPlanner'.static.IsLocalSoldier(Partner, Soldier.GetAssociatedPlayerID())
            || Seen.Find(Partner.ObjectID) != INDEX_NONE)
            continue;
        if (Seen.Length >= 6 || RemainingLOS <= 0)
        {
            Review.bPartial = true;
            break;
        }
        Seen.AddItem(Partner.ObjectID);
        CheckOpeningExposure(Partner, Review, RemainingChecks, RemainingLOS);
        if (!Partner.IsAbleToAct() || Partner.ActionPoints.Length == 0 || HasAmbushStationaryHazard(Partner)
            || class'APX_ExplosiveCoverKnowledge'.static.IsInReadyExplosionBounds(Partner.TileLocation, ReadyBounds))
            continue;
        Lanes = class'APX_PreContactPoison'.static.OpeningShotLanes(
            Partner, Partner.TileLocation, Review.Threats, true, RemainingLOS);
        if (Lanes < 0)
            Review.bPartial = true;
        if (Lanes <= 0)
            continue;
        Review.Rows.AddItem(Lanes);
        if ((Lanes & 1) != 0 && Review.SupportID == 0)
            Review.SupportID = Partner.ObjectID;
    }
    if (Review.bPartial && Review.SupportID == 0)
        Review.SupportID = -1;
}

/** A confirmed full-cost loss matters only without a remaining shot or
 * stationary help on the first contact. Incomplete evidence cannot qualify.
 */
private static function int FullCostGap(int LostCost, int AfterMoveAP, int Response, int SupportID, bool bPartial)
{
    if (!bPartial && LostCost >= 2 && AfterMoveAP > 0 && AfterMoveAP < LostCost
        && Response == 0 && SupportID == 0)
        return 1;
    return 0;
}

/** Compare one ordinary proposal. At most 32 route rays and 32 response
 * rays are drawn from the shared budget. Unused calls remain available.
 * A partial observation never certifies that a route is clear.
 */
private function float ReviewOpening(XComGameState_Unit Soldier, const out array<TTile> Path,
    const out array<StateObjectReference> Contacts, int Slot, const out array<TTile> ReadyBounds,
    out int RemainingChecks, out int RemainingTiles, out int RemainingLOS, out string Detail, out int Gap)
{
    local OpeningReadiness Review;
    local int Initial, Budget, Matched, Checks;
    local float Maximum, Cost;

    Initial = Min(32, RemainingLOS / 2);
    Budget = Initial;
    Checks = Min(96, RemainingChecks);
    Review.bPartial = !class'APX_ContactEnvelope'.static.CollectOpeningThreats(
        Soldier, Path, Contacts, Slot, Checks, RemainingTiles, Budget, Review.Threats);
    RemainingChecks -= Min(96, RemainingChecks) - Checks;
    RemainingLOS -= Initial - Budget;
    if (Review.Threats.Length == 0)
    {
        Review.AfterMoveAP = -1;
        Review.Response = -1;
        Review.SupportID = -1;
    }
    else
    {
        Initial = Min(32, RemainingLOS);
        Budget = Initial;
        ReadOpeningResponses(Soldier, Path, ReadyBounds, Review, RemainingChecks, Budget);
        RemainingLOS -= Initial - Budget;
    }
    Matched = MatchedOpeningShots(Review.Rows, Review.Threats.Length);
    Maximum = Soldier.GetMaxStat(eStat_HP);
    Cost = ContactReadinessCost(Soldier.GetCurrentStat(eStat_HP), Maximum,
        Review.Response, Review.SupportID, true, false);
    Cost = OpeningDeficitCost(Cost, Review.Threats.Length, Matched, Review.bFragileExposed);
    Gap = FullCostGap(Review.LostCost, Review.AfterMoveAP, Review.Response, Review.SupportID, Review.bPartial);
    // Same scale as two uncovered threats. Replace the smaller readiness
    // charge and keep the ordinary constructive floor and all alternatives.
    if (Gap == 1)
        Cost = FMax(Cost, 12.0);
    // Without a projected firing lane, keep a smaller incentive to let
    // someone else scout first. No rifle hit or future target is assumed.
    else if (!Review.bPartial && Review.Response == 0 && Review.SupportID == 0
        && Review.ReserveCost >= 2 && Review.AfterMoveAP > 0 && Review.AfterMoveAP < Review.ReserveCost)
        Cost = FMax(Cost, 9.0);
    // Distinguish an unpriced team response from a proven full-AP loss.
    // Either may request one independently checked shorter route.
    if (Gap == 0 && Review.bPartial && Review.Threats.Length > 0 && Matched == 0
        && Review.Response <= 0 && Review.SupportID <= 0 && Review.AfterMoveAP > 0)
    {
        Gap = 2;
        Cost = FMax(Cost, 6.0);
    }
    // A personal pistol lane cannot replace the primary or a second shooter.
    if (Gap == 0 && !Review.bPartial && Review.Response > 0 && Review.SupportID == 0 && Matched == 1
        && Review.Threats.Length > Matched && Review.ReserveCost >= 2
        && Review.AfterMoveAP > 0 && Review.AfterMoveAP < Review.ReserveCost)
    {
        Gap = 3;
        Cost = FMax(Cost, 16.0);
    }
    Cost += class'APX_ConeTerrain'.static.ApproachTerrainCost(Soldier, Path[Path.Length - 1], Review.Threats);
    Detail = "max_hp=" $ Maximum @ "after_move_ap=" $ Review.AfterMoveAP
        @ "contact_id=" $ Contacts[Slot - 1].ObjectID @ "opening_forecast=True"
        @ "response_lane=" $ Review.Response @ "support_id=" $ Review.SupportID @ "readiness_cost=" $ Cost
        @ "route_threats=" $ Review.Threats.Length @ "shooters=" $ Review.Rows.Length
        @ "matched_shots=" $ Matched @ "fragile_exposed=" $ string(Review.bFragileExposed)
        @ "readiness_partial=" $ string(Review.bPartial)
        @ "lost_ap_cost=" $ Review.LostCost @ "full_ap_gap=" $ Gap @ "reserve_ap=" $ Review.ReserveCost;
    return Cost;
}

/** The ordinary local gain can saturate at 80 after all terrain costs.
 * Compare readiness AFTER that cap for a revealed, non-urgent opening.
 * Keep the original route, native checks and existing hazard comparison.
 * Return -10000 on a stale read so the caller drops this candidate.
 */
private function float ScoreRoutineContact(XComGameState_Unit Soldier, const out array<TTile> Path,
    float BaseScore, const out array<StateObjectReference> Contacts, int HistoryIndex,
    APX_ExplosiveCoverKnowledge ExplosionSnapshot, out int RemainingLOS, out string Evidence,
    out int RemainingChecks, out int RemainingTiles, int LaterUnits, APX_ContactApproach Approach)
{
    local int Slot, Rebuilds, SharingUnits, PairShare, SightShare, PairsLeft, SightLeft, Gap;
    local XComWorldData World;
    local XComGameStateHistory History;
    local XComGameState Frame;
    local array<TTile> ReadyBounds;
    local string Detail;
    local float Cost, Score;

    Slot = RevealedOpeningSlot(Evidence);
    if (Slot <= 0 || Slot > Contacts.Length || Contacts[Slot - 1].ObjectID <= 0
        || BaseScore <= 2.0 || Path.Length < 2 || Path[0] != Soldier.TileLocation
        || !class'APX_FullIntel'.default.EnableFullIntel || Soldier.IsConcealed()
        || class'APX_MissionPlanner'.static.HasActiveMissionDeadline()
        || class'APX_MissionPlanner'.static.HasBleedingSquadmate(Soldier)
        || class'APX_MissionPlanner'.static.ShouldEvacuate(Soldier))
        return BaseScore;
    World = `XWORLD;
    History = `XCOMHISTORY;
    if (History == none || World == none || History.GetCurrentHistoryIndex() != HistoryIndex)
        return -10000.0;
    Frame = History.GetGameStateFromHistory(HistoryIndex);
    if (Frame == none)
        return -10000.0;
    Rebuilds = World.NumRebuilds;
    class'APX_ExplosiveCoverKnowledge'.static.ReadDecisionExplosionBounds(Soldier, ReadyBounds, ExplosionSnapshot);
    // The path already has its own tile allowance. Share the remaining
    // pair and sight work too, including wound checks and friendly shots.
    // Charge actual use only. Any indivisible remainder stays in the pool.
    SharingUnits = Max(1, LaterUnits + 1);
    PairShare = RemainingChecks / SharingUnits;
    SightShare = RemainingLOS / SharingUnits;
    PairsLeft = PairShare;
    SightLeft = SightShare;
    Cost = ReviewOpening(Soldier, Path, Contacts, Slot, ReadyBounds,
        PairsLeft, RemainingTiles, SightLeft, Detail, Gap);
    RemainingChecks -= PairShare - PairsLeft;
    RemainingLOS -= SightShare - SightLeft;
    if (History != `XCOMHISTORY || History.GetCurrentHistoryIndex() != HistoryIndex
        || History.GetGameStateFromHistory(HistoryIndex) != Frame
        || World != `XWORLD || World.NumRebuilds != Rebuilds)
        return -10000.0;
    if (Approach != none)
        Approach.Observe(Soldier.ObjectID, Path, Gap);
    Score = class'APX_MissionPlanner'.static.ApplyConstructiveSoftPenalty(BaseScore, Cost);
    Detail = Detail @ "hp=" $ Soldier.GetCurrentStat(eStat_HP) @ "base_score=" $ BaseScore @ "contact_score=" $ Score;
    Evidence = Evidence @ Detail;
    if (MissionRecorder != none)
        MissionRecorder.Marker("routine_contact_candidate", "unit=" $ Soldier.ObjectID @ Detail);
    return Score;
}

/** Sample each entered tile once, including places where we cannot stop.
 * A ready box only forbids landing. Possible future scenery damage is a
 * soft cost. An exhausted budget or capped estimate is not confirmed damage.
 */
private function ReadSearchScenery(XComGameState_Unit Soldier, const out array<TTile> Path,
    APX_ExplosiveCoverKnowledge ExplosionSnapshot, out int RemainingCover, out ContactSearchInfo Info)
{
    local int Step;
    local array<StateObjectReference> NoVisibleEnemies;
    local float Risk;

    class'APX_ExplosiveCoverKnowledge'.static.ReadDecisionExplosionBounds(Soldier, Info.ReadyBounds, ExplosionSnapshot);
    Info.Scenery.AddItem(0.0);
    for (Step = 1; Step < Path.Length; ++Step)
    {
        Risk = -1.0;
        if (class'APX_FullIntel'.default.EnableFullIntel && RemainingCover > 0)
        {
            --RemainingCover;
            Risk = class'APX_ExplosiveCoverKnowledge'.static.RiskAtTile(
                Soldier, Path[Step], NoVisibleEnemies, ExplosionSnapshot);
        }
        Info.Scenery.AddItem(Risk);
    }
}


/** Compare stops on one verified prefix. Track the most exposed tile even
 * when the unit cannot stop there. Only the winning prefix can be proposed.
 */
function bool RankContactSearch(XComGameState_Unit Soldier, XGUnit Visualizer, TTile GoalTile,
    const out ContactSearchInfo Info, out array<TTile> Path, out float Score, out string Evidence,
    out int RemainingLOS)
{
    local int Step, BestStep, Options, ReadyStops, ContactID;
    local float SceneryPeak, BestScenery, SceneryCost, BestSceneryCost, ReadinessCost;
    local string Readiness;
    local bool bOpening, bSceneryLimited, bBestSceneryLimited;
    local float Origin, Peak, Destination, BestPeak, BestDestination, Support;
    local float Value, BestValue, Penalty, BestPenalty;

    SceneryPeak = -1.0;
    Origin = -1.0;
    if (Info.Risk.Length == Path.Length)
        Origin = Info.Risk[0];
    Peak = Origin;
    Destination = Origin;
    Support = class'APX_MissionPlanner'.static.NearestSupportDistance(Soldier, Soldier.TileLocation);
    for (Step = 1; Step < Path.Length; ++Step)
    {
        if (Origin >= 0.0)
        {
            Destination = Info.Risk[Step];
            Peak = FMax(Peak, Destination);
        }
        SceneryPeak = FMax(SceneryPeak, Info.Scenery[Step]);
        if (Info.Scenery[Step] < 0.0 || Info.Scenery[Step] >= 42.0)
            bSceneryLimited = true;
        if (class'APX_ExplosiveCoverKnowledge'.static.IsInReadyExplosionBounds(Path[Step], Info.ReadyBounds))
        {
            ++ReadyStops;
            continue;
        }
        if (!CanEndSearchPrefix(Soldier, Visualizer, Path, Step, Support))
            continue;
        ++Options;
        Penalty = SearchExposurePenalty(Origin, Peak, Destination, Info.NewGroupStep,
            Step, Info.bFragile, Info.bPressure);
        // One worst sample, never the sum of repeated tiles in a blast box.
        SceneryCost = 0.25 * FMax(0.0, SceneryPeak);
        if (bSceneryLimited && class'APX_FullIntel'.default.EnableFullIntel)
            SceneryCost = 0.25 * 42.0;
        if (Info.bPressure)
            SceneryCost *= 0.5;
        Value = class'APX_MissionPlanner'.static.AdvanceEndpointScore(float(Step),
            class'APX_MissionPlanner'.static.AdvanceCoverLevel(Soldier, Path[Step], GoalTile)) - Penalty - SceneryCost;
        if (BestStep == 0 || Value > BestValue)
        {
            BestStep = Step;
            BestValue = Value;
            BestPenalty = Penalty;
            BestScenery = SceneryPeak;
            bBestSceneryLimited = bSceneryLimited;
            BestSceneryCost = SceneryCost;
            BestPeak = Peak;
            BestDestination = Destination;
        }
    }
    if (BestStep == 0)
        return false;
    bOpening = Info.NewGroupStep > 0 && Info.NewGroupStep <= BestStep;
    ContactID = Info.RememberedID;
    if (bOpening)
        ContactID = Info.DetectorID;
    ReadinessCost = ReviewContactMover(Soldier, Path[BestStep], ContactID,
        bOpening, Info.bPressure, Info.ReadyBounds, RemainingLOS, Readiness);
    Score = SearchOrderValue(BestPenalty + BestSceneryCost + ReadinessCost, Info.Ammo, Info.bFragile, Info.bPressure);
    Evidence = "search_steps=" $ BestStep @ "probed_steps=" $ (Path.Length - 1) @ "legal_stops=" $ Options
        @ "hp=" $ Info.Health @ "fragile=" $ string(Info.bFragile) @ "ammo=" $ Info.Ammo
        @ "pressure=" $ string(Info.bPressure) @ "risk_start=" $ Origin @ "risk_peak=" $ BestPeak
        @ "risk_end=" $ BestDestination @ "other_group_step=" $ Info.NewGroupStep
        @ "exposure_penalty=" $ BestPenalty @ "ready_stops_skipped=" $ ReadyStops
        @ "scenery_peak=" $ BestScenery @ "scenery_cost=" $ BestSceneryCost
        @ "scenery_limited=" $ string(bBestSceneryLimited) @ Readiness @ "search_score=" $ Score;
    if (BestStep < Path.Length - 1)
        Path.Remove(BestStep + 1, Path.Length - BestStep - 1);
    return true;
}

/** Propose one short response-preserving move for squad-wide comparison.
 * The current map and history must match the shared decision snapshot.
 * Reject stale output, including any candidate assembled before a rebuild.
 */
function bool ChooseContactSearchMove(XComGameState_Unit UnitState,
    out array<TTile> Path, out float Score, const out array<StateObjectReference> KnownUnits,
    bool bComplete, bool bPressure, int HistoryIndex, out int RemainingChecks,
    out int RemainingTiles, out int RemainingLOS, out string Evidence,
    APX_ExplosiveCoverKnowledge ExplosionSnapshot, out int RemainingCover)
{
    local XGUnit Visualizer;
    local XComGameStateHistory History;
    local XComWorldData World;
    local TTile GoalTile;
    local int Rebuilds;
    local ContactSearchInfo Info;

    Path.Length = 0;
    Score = 0.0;
    Evidence = "";
    History = `XCOMHISTORY;
    World = `XWORLD;
    if (UnitState == none || World == none || History == none
        || History.GetCurrentHistoryIndex() != HistoryIndex)
        return false;
    Visualizer = XGUnit(UnitState.GetVisualizer());
    if (Visualizer == none || Visualizer.m_kReachableTilesCache == none)
        return false;
    Rebuilds = World.NumRebuilds;
    if (!BuildContactSearchPath(UnitState, Visualizer, Path, GoalTile))
    {
        Path.Length = 0;
        return false;
    }
    Info.bPressure = bPressure;
    ReadSearchScenery(UnitState, Path, ExplosionSnapshot, RemainingCover, Info);
    ReadContactSearchRisk(UnitState, GoalTile, Path, KnownUnits, bComplete, HistoryIndex,
        RemainingChecks, RemainingTiles, RemainingLOS, Info);
    if (!RankContactSearch(UnitState, Visualizer, GoalTile, Info, Path, Score, Evidence, RemainingLOS)
        || History != `XCOMHISTORY || History.GetCurrentHistoryIndex() != HistoryIndex
        || World != `XWORLD || World.NumRebuilds != Rebuilds)
    {
        Path.Length = 0;
        Score = 0.0;
        Evidence = "";
        return false;
    }
    if (MissionRecorder != none)
        MissionRecorder.Marker("contact_search_candidate", "unit=" $ UnitState.ObjectID @ Evidence);
    return true;
}

static function APX_Controller GetOrCreate()
{
    local WorldInfo World;
    local APX_Controller Existing;

    World = class'WorldInfo'.static.GetWorldInfo();
    if (World == none)
        return none;
    foreach World.AllActors(class'APX_Controller', Existing)
    {
        if (!Existing.bDeleteMe)
            return Existing;
    }
    return World.Spawn(class'APX_Controller');
}

simulated event PostBeginPlay()
{
    super.PostBeginPlay();
    LastTurn = INDEX_NONE;
    Status = StatusOff;
    ResetWaitHeartbeat();
}

function bool IsEnabled()
{
    return bEnabled;
}

function string GetStatusText()
{
    return Status @ "[" $ string(ToggleKey) $ "]";
}

// The passive HUD may run while autoplay is off. Forward only to an already
// started recorder; observing text must never start recording or issue orders.
function RecordDisplayedScore(string DisplayText)
{
    if (MissionRecorder != none)
        MissionRecorder.RecordHUDScore(DisplayText);
}

function ResetBerserkerFocus()
{
    BerserkerFocusGroupID = 0;
    BerserkerFocusHistory = none;
    BerserkerFocusStartIndex = -1;
    BerserkerFocusLastHistory = -1;
    BerserkerFocusBattleID = 0;
    BerserkerFocusPlayerID = 0;
}

function ResetRangedFocus()
{
    RangedFocusGroupID = 0;
    RangedFocusHistory = none;
    RangedFocusStartIndex = -1;
    RangedFocusBattleID = 0;
    RangedFocusLastHistory = -1;
    RangedFocusPlayerID = 0;
}

function StopAutoplay(string Reason, optional bool bPreservePendingHack = false)
{
    bEnabled = false;
    FireContext = none;
    RejectedFireFrame = none;
    RejectedContactFrame = none;
    RejectedSkillFrame = none;
    RepeatRisk = none;
    Status = StatusOff;
    UntilDecision = 0.0;
    LastWaitReason = '';
    LastWaitDetails = "";
    ResetWaitHeartbeat();
    ResetBerserkerFocus();
    NativeOpeningStrikesThisTurn = 0;
    bPreContactPoisonPrepared = false;
    ResetRangedFocus();
    if (RoutineOverwatch != none)
        RoutineOverwatch.ResetTracking();
    if (PatrolAmbushPlanner != none)
        PatrolAmbushPlanner.Reset();
    if (RouteTempo != none)
        RouteTempo.Reset();
    // A user pause may happen before the hack UI has even appeared. Keep only
    // the exact submitted context, so resuming cannot claim a later manual hack
    // that happens to reuse the same soldier and ability IDs.
    if (!bPreservePendingHack)
    {
        OwnedAbilityID = 0;
        OwnedSourceID = 0;
        OwnedActionContext = none;
    }
    OwnedHackScreen = none;
    if (AreaPlanner != none)
        AreaPlanner.Cleanup();
    if (MissionRecorder != none)
        MissionRecorder.Marker("autoplay_stop", Reason);
    `log("Stopped:" @ Reason, , 'AutoplayXCom2');
}

function StopWithStatus(string Reason, string DisplayStatus)
{
    StopAutoplay(Reason);
    Status = DisplayStatus;
}

function Toggle()
{
    if (bEnabled)
    {
        StopAutoplay("User toggle", true);
        return;
    }
    // Also checked on every decision; never take over multiplayer or replays.
    if (`TACTICALRULES == none || !`TACTICALRULES.TacticalGameIsInPlay()
        || class'Engine'.static.GetEngine().IsMultiPlayerGame()
        || `REPLAY.bInReplay || `REPLAY.bInTutorial)
    {
        Status = StatusUnavailable;
        return;
    }
    bEnabled = true;
    LastWaitReason = '';
    LastWaitDetails = "";
    ResetWaitHeartbeat();
    UntilDecision = FMax(0.25, DecisionInterval);
    Status = StatusActive;
    // Enabling midway through a turn should not count earlier player actions.
    LastTurn = INDEX_NONE;
    `log("Enabled", , 'AutoplayXCom2');
}

// Stock WOTC keeps these passive screens ABOVE UITacticalHUD in its stack.
// In particular, InitUIScreensComplete pushes UITurnOverlay and then
// UISpecialMissionHUD. The raw top screen therefore need not be the HUD.
// Never allow an arbitrary non-consuming screen: menus can evaluate input too.
function bool IsPassiveTacticalOverlay(UIScreen Screen)
{
    return UITurnOverlay(Screen) != none
        || UISpecialMissionHUD(Screen) != none
        || UIChallengeModeHUD(Screen) != none
        || UIUnitFlagManager(Screen) != none
        || UIEnemyArrowContainer(Screen) != none
        || UITooltipMgr(Screen) != none
        || UIEventNotices(Screen) != none;
}

function name GetUIBlockReason(XComTacticalController PC, out string Details)
{
    local XComPresentationLayer Pres;
    local UIScreenStack Stack;
    local UITacticalHUD HUD;
    local UIScreen Screen;
    local int Index;

    Details = "";
    Pres = XComPresentationLayer(PC.Pres);
    if (Pres == none || Pres.Get2DMovie() == none)
        return 'HUD';
    Stack = Pres.ScreenStack;
    HUD = Pres.GetTacticalHUD();
    if (Stack == none || HUD == none)
        return 'HUD';
    if (Stack.IsInputBlocked)
        return 'InputBlocked';
    // Dialogs live on the movie, not necessarily in ScreenStack. Wait for
    // non-modal confirmations as well as those already covered by IsBusy().
    if (Pres.Get2DMovie().DialogBox != none
        && Pres.Get2DMovie().DialogBox.ShowingDialog())
        return 'Dialog';
    if (PC.IsBusy())
        return 'UIBusy';
    if (!HUD.bIsInited || !HUD.bIsVisible || HUD.bIsRemoved
        || HUD.bIsPendingRemoval || HUD.m_kAbilityHUD == none)
        return 'HUD';

    // Inspect only the part of the stack above this actual HUD instance.
    // Unknown visible/opening screens block, even if they do not consume input.
    for (Index = 0; Index < Stack.Screens.Length; ++Index)
    {
        Screen = Stack.Screens[Index];
        if (Screen == HUD)
        {
            // Target selection is inside the HUD, not a separate screen.
            if (HUD.GetTargetingMethod() != none)
                return 'Targeting';
            return '';
        }
        if (Screen == none || Screen.bIsRemoved)
            continue;
        if (Screen.bIsInited && !Screen.bIsVisible)
            continue;
        if (IsPassiveTacticalOverlay(Screen))
        {
            // Match stock input readiness while an overlay is still loading.
            if (!Screen.bIsInited)
            {
                Details = string(Screen.Class.Name);
                return 'HUD';
            }
            if (!Screen.ConsumesInput())
                continue;
        }
        Details = string(Screen.Class.Name);
        return 'Menu';
    }
    // A detached HUD reference cannot authorize issuing an order.
    return 'HUD';
}

function string DescribeUIStack(XComTacticalController PC)
{
    local XComPresentationLayer Pres;
    local UIScreenStack Stack;
    local UIScreen Screen;
    local string Result;
    local int Index;

    if (PC == none || PC.Pres == none || PC.Pres.ScreenStack == none)
        return "no presentation / stack";
    Stack = PC.Pres.ScreenStack;
    Result = "InputBlocked=" $ string(Stack.IsInputBlocked);
    Pres = XComPresentationLayer(PC.Pres);
    if (Pres != none && Pres.Get2DMovie() != none)
    {
        Result @= "PCBusy=" $ string(PC.IsBusy())
            @ "movieInit=" $ string(Pres.Get2DMovie().bIsInited)
            @ "modalScreens=" $ string(Pres.Get2DMovie().NumModalScreens);
        if (Pres.Get2DMovie().DialogBox != none)
            Result @= "dialog=" $ string(Pres.Get2DMovie().DialogBox.ShowingDialog());
    }
    for (Index = 0; Index < Min(16, Stack.Screens.Length); ++Index)
    {
        Screen = Stack.Screens[Index];
        if (Screen == none)
            continue;
        Result $= " | " $ string(Index) $ ":" $ string(Screen.Class.Name)
            @ "visible=" $ string(Screen.bIsVisible)
            @ "init=" $ string(Screen.bIsInited)
            @ "removed=" $ string(Screen.bIsRemoved)
            @ "input=" $ string(Screen.InputState);
    }
    return Result;
}

// Pure scheduling contracts; a single long frame never prints a burst.
static function bool IsWaitHeartbeatDue(float ElapsedSeconds, float NextDueSeconds)
{
    return NextDueSeconds > 0.0 && ElapsedSeconds >= NextDueSeconds;
}

static function float ScheduleNextWaitHeartbeat(float ElapsedSeconds, float RepeatSeconds)
{
    return ElapsedSeconds + FClamp(RepeatSeconds, 15.0, 180.0);
}

function ResetWaitHeartbeat()
{
    WaitElapsedSeconds = 0.0;
    NextWaitHeartbeatSeconds = FClamp(WaitHeartbeatFirstSeconds, 10.0, 120.0);
    WaitHeartbeatHistory = none;
    WaitHeartbeatStartState = INDEX_NONE;
    WaitHeartbeatLastHistory = INDEX_NONE;
}

function BeginWaitHeartbeat()
{
    ResetWaitHeartbeat();
    WaitHeartbeatHistory = `XCOMHISTORY;
    if (WaitHeartbeatHistory != none)
    {
        WaitHeartbeatStartState = WaitHeartbeatHistory.FindStartStateIndex();
        WaitHeartbeatLastHistory = WaitHeartbeatHistory.GetCurrentHistoryIndex();
    }
}

// Called only while autoplay runs and the game is not paused. Expensive
// inspection happens at most once after the initial delay and then at the
// bounded repeat interval; neither the rule engine nor visualization is edited.
function MaybeRecordWaitHeartbeat(float DeltaTime, XComTacticalController PC)
{
    local XComGameStateHistory History;
    local XComGameStateVisualizationMgr Visualizer;
    local XComPresentationLayer Presentation;
    local UITacticalHUD HUD;
    local int CurrentHistory, StartHistory, LastVisualized, CurrentVisualFrame;
    local int HistoryDelta;
    local bool bHUDVisible;
    local string Fields;

    if (!bEnabled || LastWaitReason == '' || PC == none)
        return;

    WaitElapsedSeconds += FMax(0.0, DeltaTime);
    if (!IsWaitHeartbeatDue(WaitElapsedSeconds, NextWaitHeartbeatSeconds))
        return;

    History = `XCOMHISTORY;
    if (History == none)
    {
        ResetWaitHeartbeat();
        return;
    }
    CurrentHistory = History.GetCurrentHistoryIndex();
    StartHistory = History.FindStartStateIndex();
    // A new tactical history, a new mission, or a rewind must not inherit
    // elapsed time or progress counters from the previous mission.
    if (History != WaitHeartbeatHistory
        || StartHistory != WaitHeartbeatStartState
        || CurrentHistory < WaitHeartbeatLastHistory)
    {
        BeginWaitHeartbeat();
        return;
    }

    HistoryDelta = CurrentHistory - WaitHeartbeatLastHistory;
    WaitHeartbeatLastHistory = CurrentHistory;
    NextWaitHeartbeatSeconds = ScheduleNextWaitHeartbeat(
        WaitElapsedSeconds, WaitHeartbeatRepeatSeconds);

    LastVisualized = INDEX_NONE;
    CurrentVisualFrame = INDEX_NONE;
    Visualizer = `XCOMVISUALIZATIONMGR;
    if (Visualizer != none)
    {
        LastVisualized = Visualizer.LastStateHistoryVisualized;
        CurrentVisualFrame = Visualizer.GetCurrenHistoryFrame();
    }
    Presentation = XComPresentationLayer(PC.Pres);
    if (Presentation != none)
        HUD = Presentation.GetTacticalHUD();
    bHUDVisible = HUD != none && HUD.bIsVisible && !HUD.bIsRemoved;

    Fields = "age_s=" $ WaitElapsedSeconds
        $ "|reason=" $ string(LastWaitReason)
        $ "|enabled=" $ string(bEnabled)
        $ "|history=" $ CurrentHistory
        $ "|history_delta=" $ HistoryDelta
        $ "|start_history=" $ StartHistory
        $ "|visualized_history=" $ LastVisualized
        $ "|visualizer_frame=" $ CurrentVisualFrame
        $ "|hud_visible=" $ string(bHUDVisible);
    if (`TACTICALRULES != none)
    {
        Fields $= "|rules_state=" $ string(`TACTICALRULES.GetStateName())
            $ "|team=" $ string(`TACTICALRULES.GetUnitActionTeam())
            $ "|waiting_states=" $ string(`TACTICALRULES.IsWaitingForNewStates())
            $ "|waiting_visualizer=" $ string(`TACTICALRULES.WaitingForVisualizer());
    }
    if (MissionRecorder != none)
        MissionRecorder.Marker("wait_heartbeat", Fields);
    `log("Wait heartbeat|" $ Fields, , 'AutoplayXCom2');
}

function SetWaitStatus(name Reason, string DisplayStatus, optional string Details)
{
    local XComTacticalController PC;

    Status = DisplayStatus;
    if (Reason != LastWaitReason)
        BeginWaitHeartbeat();
    // Log transitions rather than every Tick. Keep internal class names in
    // Launch.log; the player sees the localized, readable status above.
    if (Reason == LastWaitReason && Details == LastWaitDetails)
        return;
    LastWaitReason = Reason;
    LastWaitDetails = Details;
    if (MissionRecorder != none)
        MissionRecorder.Marker("wait", string(Reason) @ Details);
    `log("Waiting:" @ string(Reason) @ Details, , 'AutoplayXCom2');
    PC = XComTacticalController(WorldInfo.GetALocalPlayerController());
    `log("UI stack:" @ DescribeUIStack(PC), , 'AutoplayXCom2');
}

static function bool IsMatchingEndTurnEvidence(bool bSkipTurn,
    int RequestedPlayerID, int ContextPlayerID)
{
    return bSkipTurn && RequestedPlayerID > 0 && ContextPlayerID == RequestedPlayerID;
}

static function bool HasEndTurnTransition(int RequestedPlayerID, int RequestedTurn,
    int CurrentActionPlayerID, int CurrentOwnTurn)
{
    return RequestedPlayerID > 0 && RequestedTurn >= 0 && CurrentOwnTurn >= RequestedTurn
        && ((CurrentActionPlayerID > 0 && CurrentActionPlayerID != RequestedPlayerID)
            || CurrentOwnTurn > RequestedTurn);
}

static function bool EndTurnWaitExpired(float WaitSeconds)
{
    return WaitSeconds >= 5.0;
}

function ResetEndTurnRequest()
{
    bEndTurnPending = false;
    bEndTurnRequested = false;
    EndTurnHistory = none;
    EndTurnPlayerID = 0;
    EndTurnPlayerTurn = INDEX_NONE;
    EndTurnBattleID = 0;
    EndTurnStartStateIndex = INDEX_NONE;
    EndTurnRequestHistory = INDEX_NONE;
    EndTurnHistoryCursor = INDEX_NONE;
    EndTurnWaitSeconds = 0.0;
}

function bool EndTurnTicketIsCurrent()
{
    local XComGameState_BattleData BattleData;

    if (EndTurnHistory == none || EndTurnHistory != `XCOMHISTORY
        || `TACTICALRULES == none
        || EndTurnHistory.FindStartStateIndex() != EndTurnStartStateIndex
        || EndTurnHistory.GetCurrentHistoryIndex() < EndTurnRequestHistory)
        return false;
    BattleData = XComGameState_BattleData(EndTurnHistory.GetSingleGameStateObjectForClass(
        class'XComGameState_BattleData', true));
    return BattleData != none && BattleData.ObjectID == EndTurnBattleID;
}

/** Consume the confirmed native ticket and attribute any pending patrol wait for this turn. */
function ConfirmEndTurnRequest(string Evidence, int EvidenceHistory, optional bool bCommittedSkip)
{
    bEndTurnPending = false;
    bEndTurnRequested = true;
    // An interrupt can temporarily give another player initiative in the same turn.
    if (PatrolAmbushPlanner != none && (bCommittedSkip
        || PatrolAmbushPlanner.FindWaitRosterHistory(EvidenceHistory) != INDEX_NONE))
        PatrolAmbushPlanner.NoteWaitConfirmed(EndTurnPlayerTurn, MissionRecorder,
            EndTurnRequestHistory, Evidence);
    if (MissionRecorder != none)
        MissionRecorder.Marker("end_turn_confirmed", "player=" $ EndTurnPlayerID
            @ "turn=" $ EndTurnPlayerTurn @ "history=" $ EvidenceHistory
            @ "evidence=" $ Evidence);
}

// The stock XGPlayer.EndTurn submits SkipTurn but always returns false. Only
// committed history or an actual player/turn transition confirms our request.
function bool PollEndTurnRequest(float DeltaTime)
{
    local XComGameState Frame;
    local XComGameStateContext_TacticalGameRule RuleContext;
    local XComGameState_Player PlayerState;
    local StateObjectReference CurrentPlayer;
    local int EndIndex, ScanEnd;

    if (!bEndTurnPending)
    {
        if (bEndTurnRequested && !EndTurnTicketIsCurrent())
        {
            ResetEndTurnRequest();
            StopWithStatus("End turn context changed after confirmation", StatusRejected);
            return true;
        }
        return false;
    }
    if (!EndTurnTicketIsCurrent())
    {
        ResetEndTurnRequest();
        StopWithStatus("End turn context changed before confirmation", StatusRejected);
        return true;
    }
    EndIndex = EndTurnHistory.GetCurrentHistoryIndex();
    ScanEnd = Min(EndIndex, EndTurnHistoryCursor + 256);
    while (EndTurnHistoryCursor < ScanEnd)
    {
        ++EndTurnHistoryCursor;
        Frame = EndTurnHistory.GetGameStateFromHistory(EndTurnHistoryCursor);
        if (Frame == none)
            continue;
        RuleContext = XComGameStateContext_TacticalGameRule(Frame.GetContext());
        if (RuleContext != none && IsMatchingEndTurnEvidence(
            RuleContext.GameRuleType == eGameRule_SkipTurn,
            EndTurnPlayerID, RuleContext.PlayerRef.ObjectID))
        {
            ConfirmEndTurnRequest("skip_turn_history", EndTurnHistoryCursor, true);
            return true;
        }
    }
    CurrentPlayer = `TACTICALRULES.GetCachedUnitActionPlayerRef();
    PlayerState = XComGameState_Player(EndTurnHistory.GetGameStateForObjectID(EndTurnPlayerID));
    if (PlayerState != none && HasEndTurnTransition(EndTurnPlayerID, EndTurnPlayerTurn,
        CurrentPlayer.ObjectID, PlayerState.PlayerTurnCount))
    {
        ConfirmEndTurnRequest("player_or_turn_transition", EndIndex);
        return true;
    }
    EndTurnWaitSeconds += FMax(0.0, DeltaTime);
    if (EndTurnWaitExpired(EndTurnWaitSeconds) && EndTurnHistoryCursor >= EndIndex)
    {
        if (MissionRecorder != none)
            MissionRecorder.Marker("end_turn_unconfirmed", "player=" $ EndTurnPlayerID
                @ "turn=" $ EndTurnPlayerTurn @ "history=" $ EndIndex
                @ "request_history=" $ EndTurnRequestHistory);
        // Keep this ticket: a delayed confirmation may still arrive. Merely
        // toggling OFF/ON must not submit another request for this same turn.
        StopWithStatus("End turn was not confirmed by game history", StatusRejected);
        return true;
    }
    SetWaitStatus('EndTurnPending', StatusWaiting, "player=" $ EndTurnPlayerID
        @ "turn=" $ EndTurnPlayerTurn @ "history=" $ EndIndex);
    return true;
}

function RequestEndTurn(XComTacticalController PC)
{
    local XComGameState_Player PlayerState;
    local XComGameState_BattleData BattleData;
    local StateObjectReference CurrentPlayer;
    local bool bNativeReturn;

    if (bEndTurnPending || bEndTurnRequested)
        return;
    if (PC == none || PC.m_XGPlayer == none || `TACTICALRULES == none || `XCOMHISTORY == none)
        return;
    CurrentPlayer = `TACTICALRULES.GetCachedUnitActionPlayerRef();
    if (CurrentPlayer.ObjectID <= 0 || CurrentPlayer.ObjectID != PC.m_XGPlayer.ObjectID
        || CurrentPlayer.ObjectID != `TACTICALRULES.GetLocalClientPlayerObjectID())
    {
        StopWithStatus("End turn belongs to a different player", StatusRejected);
        return;
    }
    PlayerState = XComGameState_Player(`XCOMHISTORY.GetGameStateForObjectID(CurrentPlayer.ObjectID));
    BattleData = XComGameState_BattleData(`XCOMHISTORY.GetSingleGameStateObjectForClass(
        class'XComGameState_BattleData', true));
    if (PlayerState == none || BattleData == none)
    {
        StopWithStatus("End turn player or battle state unavailable", StatusRejected);
        return;
    }
    EndTurnHistory = `XCOMHISTORY;
    EndTurnPlayerID = CurrentPlayer.ObjectID;
    EndTurnPlayerTurn = PlayerState.PlayerTurnCount;
    EndTurnBattleID = BattleData.ObjectID;
    EndTurnStartStateIndex = EndTurnHistory.FindStartStateIndex();
    EndTurnRequestHistory = EndTurnHistory.GetCurrentHistoryIndex();
    EndTurnHistoryCursor = EndTurnRequestHistory;
    EndTurnWaitSeconds = 0.0;
    bEndTurnPending = true;
    bNativeReturn = PC.PerformEndTurn(ePlayerEndTurnType_PlayerInput);
    if (MissionRecorder != none)
        MissionRecorder.Marker("end_turn_requested", "player=" $ EndTurnPlayerID
            @ "turn=" $ EndTurnPlayerTurn @ "history=" $ EndTurnRequestHistory
            @ "native_return=" $ string(bNativeReturn));
    PollEndTurnRequest(0.0);
}

simulated event Tick(float DeltaTime)
{
    local XComTacticalController PC;
    local bool bToggleDown;
    local name UIBlockReason;
    local string UIBlockDetails;

    PC = XComTacticalController(WorldInfo.GetALocalPlayerController());
    if (PC == none || PC.PlayerInput == none)
        return;

    // Poll the physical key independently of the HUD. Stock HUD is hidden on
    // enemy/reflex turns. Escape stops without consuming the game's pause key.
    bToggleDown = PC.PlayerInput.PressedKeys.Find(ToggleKey) != INDEX_NONE;
    if (bToggleDown && !bToggleWasDown)
        Toggle();
    bToggleWasDown = bToggleDown;
    if (bEnabled && PC.PlayerInput.PressedKeys.Find('Escape') != INDEX_NONE)
        StopAutoplay("Escape", true);

    // Recording is observational and continues through alien turns and a user
    // stop, so incoming fire and the result of the last order are not lost.
    if (EnableMissionRecording && MissionRecorder == none && bEnabled
        && PC.m_XGPlayer != none)
    {
        MissionRecorder = new(self) class'APX_MissionRecorder';
        MissionRecorder.Start(PC.m_XGPlayer.ObjectID);
    }
    if (MissionRecorder != none)
    {
        if (MissionRecorder.AwaitingTerminalScore() || (`TACTICALRULES != none && `TACTICALRULES.HasTacticalGameEnded()))
            MissionRecorder.Finish("tactical_game_ended", DeltaTime);
        else
        {
            UntilObservation -= DeltaTime;
            if (UntilObservation <= 0.0)
            {
                UntilObservation = FMax(0.5, RecordingInterval);
                MissionRecorder.Observe(bEnabled ? "autoplay" : "manual");
            }
        }
    }
    if (!bEnabled)
        return;

    if (`TACTICALRULES == none || !`TACTICALRULES.TacticalGameIsInPlay()
        || `TACTICALRULES.HasTacticalGameEnded())
    {
        StopAutoplay("Mission ended or world changed");
        return;
    }
    if (class'Engine'.static.GetEngine().IsMultiPlayerGame()
        || `REPLAY.bInReplay || `REPLAY.bInTutorial)
    {
        StopWithStatus("Unsupported game mode", StatusUnavailable);
        return;
    }
    if (WorldInfo.Pauser != none)
    {
        SetWaitStatus('GamePaused', StatusGamePaused);
        return;
    }

    // Observe long waits before any early-returning UI/rules/end-turn gate.
    // Pauses and manual OFF never accumulate diagnostic wait time.
    MaybeRecordWaitHeartbeat(DeltaTime, PC);

    // Confirm a pending submission even while the HUD hides for the turn
    // transition. Never send a duplicate request while it is being observed.
    if (PollEndTurnRequest(DeltaTime))
        return;

    // A hack issued by us owns a blocking screen and visualization. Handle it
    // before the idle check; never dismiss unrelated dialogs or player hacks.
    if (HandleOwnedHack(DeltaTime))
        return;

    UIBlockReason = GetUIBlockReason(PC, UIBlockDetails);
    if (UIBlockReason != '')
    {
        switch (UIBlockReason)
        {
        case 'HUD':
            SetWaitStatus(UIBlockReason, StatusHUDWaiting, UIBlockDetails);
            break;
        case 'InputBlocked':
        case 'UIBusy':
            SetWaitStatus(UIBlockReason, StatusInputBlocked, UIBlockDetails);
            break;
        case 'Targeting':
            SetWaitStatus(UIBlockReason, StatusTargeting, UIBlockDetails);
            break;
        case 'Dialog':
            SetWaitStatus(UIBlockReason, StatusDialog, UIBlockDetails);
            break;
        default:
            SetWaitStatus(UIBlockReason, StatusModal, UIBlockDetails);
            break;
        }
        return;
    }
    if (!`TACTICALRULES.IsInState('TurnPhase_UnitActions')
        || `TACTICALRULES.GetUnitActionTeam() != eTeam_XCom
        || `TACTICALRULES.UnitActionPlayerIsAI()
        || !`TACTICALRULES.IsWaitingForNewStates()
        || !class'XComGameStateVisualizationMgr'.static.VisualizerIdleAndUpToDateWithHistory()
        || `TACTICALRULES.WaitingForVisualizer())
    {
        SetWaitStatus('GameRules', StatusWaiting,
            "state=" $ string(`TACTICALRULES.GetStateName())
            @ "team=" $ string(`TACTICALRULES.GetUnitActionTeam())
            @ "AI=" $ string(`TACTICALRULES.UnitActionPlayerIsAI())
            @ "waitingStates=" $ string(`TACTICALRULES.IsWaitingForNewStates())
            @ "visualizerIdle=" $ string(class'XComGameStateVisualizationMgr'.static.VisualizerIdleAndUpToDateWithHistory())
            @ "waitingVisualizer=" $ string(`TACTICALRULES.WaitingForVisualizer()));
        return;
    }

    if (LastWaitReason != '')
    {
        ResetWaitHeartbeat();
        `log("Ready: tactical HUD and game rules allow orders", , 'AutoplayXCom2');
        LastWaitReason = '';
        LastWaitDetails = "";
    }
    Status = StatusActive;
    UntilDecision -= DeltaTime;
    if (UntilDecision > 0.0)
        return;
    UntilDecision = FMax(0.25, DecisionInterval);
    MakeDecision(PC);
    // Existing decision records, including stop, chosen result and native
    // end-turn request, take precedence over optional diagnostics.
    if (MissionRecorder != none)
    {
        MissionRecorder.FlushRoutineOverwatchMarkers();
        MissionRecorder.FlushEnvironmentTargets();
    }
}

function bool HandleOwnedHack(float DeltaTime)
{
    local UIHackingScreen Hack;
    local int Index, BestReward;
    local float Chance, BestChance;

    if (`SCREENSTACK == none)
        return false;
    Hack = UIHackingScreen(`SCREENSTACK.GetCurrentScreen());
    if (Hack == none)
    {
        OwnedHackScreen = none;
        HackScreenAge = 0.0;
        return false;
    }
    SetWaitStatus('Hacking', StatusModal, string(Hack.Class.Name));
    if (!AutoCompleteOwnedHacks || !Hack.bIsInited || Hack.OriginalContext == none
        || OwnedActionContext == none || Hack.OriginalContext != OwnedActionContext
        || OwnedAbilityID == 0
        || Hack.OriginalContext.InputContext.AbilityRef.ObjectID != OwnedAbilityID
        || Hack.OriginalContext.InputContext.SourceObject.ObjectID != OwnedSourceID)
        return true;
    if (`SCREENSTACK.IsInputBlocked)
        return true;
    if (OwnedHackScreen != Hack)
    {
        OwnedHackScreen = Hack;
        HackScreenAge = 0.0;
    }
    HackScreenAge += DeltaTime;
    if (Hack.bWaitingForInput)
    {
        Hack.HackEnded();
        OwnedAbilityID = 0;
        OwnedSourceID = 0;
        OwnedActionContext = none;
        OwnedHackScreen = none;
        return true;
    }
    if (Hack.m_hackStarted || Hack.HackRewards.Length < 3
        || Hack.FinalizeHackAbility == none
        || HackScreenAge < FMax(2.0, Hack.m_introDuration + 0.25))
        return true;

    // Use the displayed success chances only, never the hidden RNG result.
    // Objective hacks still apply their stock guaranteed mission effect.
    BestReward = INDEX_NONE;
    BestChance = -1.0;
    for (Index = 1; Index < Hack.HackRewards.Length; ++Index)
    {
        if (Hack.HackRewards[Index].bBadThing)
            continue;
        Chance = Hack.GetHackChance(Index);
        if (Chance > BestChance)
        {
            BestChance = Chance;
            BestReward = Index;
        }
    }
    if (BestReward != INDEX_NONE)
    {
        Hack.SelectedHackRewardOption = BestReward;
        Hack.RefreshPreviewState();
        Hack.InitiateHack();
    }
    return true;
}

/** Permit X4 route recovery only when the best ordinary squad action is no better than idle Overwatch. */
static function bool ShouldSearchSabotageRecovery(float BestNormalScore, bool bMonumentMission)
{
    return bMonumentMission && BestNormalScore <= 2.0;
}

/** Resolve a native squad member against current history and return an actionable, player-owned soldier. */
static function XComGameState_Unit ResolveRecoverySoldier(XGUnit Member, int PlayerID)
{
    local XComGameState_Unit Soldier;

    if (Member == none || Member.ObjectID <= 0)
        return none;
    Soldier = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Member.ObjectID));
    if (Soldier == none || Soldier.GetMyTemplate() == none
        || Soldier.GetAssociatedPlayerID() != PlayerID || Soldier.GetTeam() != eTeam_XCom
        || !Soldier.IsAlive() || !Soldier.IsAbleToAct() || Soldier.IsCivilian()
        || Soldier.bRemoved || Soldier.bRemovedFromPlay || Soldier.GetMyTemplate().bIsCosmetic)
        return none;
    return Soldier;
}

/** Copy this soldier's same-turn visited destinations so recovery can try another route. */
function GetVisitedRecoveryEndpoints(int SoldierID, out array<TTile> Endpoints)
{
    local VisitedPosition Position;

    Endpoints.Length = 0;
    foreach VisitedPositions(Position)
    {
        if (Position.UnitID == SoldierID)
            Endpoints.AddItem(Position.Tile);
    }
}

/**
 * Select the best executable recovery move found on the local squad's roster.
 * The callers' remaining route-inspection budgets are consumed across all soldiers.
 * On success update BestUnit, BestPath and BestScore together. On failure retain
 * the caller's previous plan. MakeDecision owns final native movement dispatch.
 */
function bool SelectSquadSabotageRecovery(XGPlayer SquadPlayer,
    out XComGameState_Unit BestUnit, out array<TTile> BestPath, out float BestScore,
    const out array<StateObjectReference> ContactUnits,
    const out array<StateObjectReference> ContactInteractives,
    bool bSnapshotComplete, string SnapshotReason, out int RemainingContactDetectors,
    out int RemainingContactTiles, out int RemainingContactLOS, out int RemainingCoverChecks,
    out int RemainingConcealmentChecks, out int RemainingTempoCoverChecks,
    optional APX_ExplosiveCoverKnowledge ExplosionSnapshot)
{
    local XGSquad Squad;
    local XComGameState_Unit Soldier;
    local array<TTile> CandidatePath, VisitedEndpoints;
    local float Score;
    local string Reason;
    local int Index, Count;
    local bool bFound, bSelected;

    if (SquadPlayer == none || SquadPlayer.m_kSquad == none)
        return false;
    Squad = SquadPlayer.m_kSquad;
    if (Squad.m_kPlayer != SquadPlayer)
        return false;
    Count = Squad.GetNumMembers();
    if (Count <= 0 || Count > 24)
        return false;

    for (Index = 0; Index < Count; ++Index)
    {
        Soldier = ResolveRecoverySoldier(Squad.GetMemberAt(Index), SquadPlayer.ObjectID);
        if (Soldier == none)
            continue;
        GetVisitedRecoveryEndpoints(Soldier.ObjectID, VisitedEndpoints);
        bFound = class'APX_MissionPlanner'.static.ChooseSabotageCCRecoveryMove(
            Soldier, CandidatePath, Score, Reason, ContactUnits, ContactInteractives,
            bSnapshotComplete, SnapshotReason, RemainingContactDetectors, RemainingContactTiles,
            RemainingContactLOS, RemainingCoverChecks, RemainingConcealmentChecks,
            RemainingTempoCoverChecks, VisitedEndpoints, ExplosionSnapshot);
        if (MissionRecorder != none)
            MissionRecorder.Marker("objective_recovery_scan", "unit=" $ Soldier.ObjectID
                @ "found=" $ string(bFound) @ "reason=" $ Reason
                @ "native_blue_only=True" @ "horizon_ai_turns=0");
        if (!bFound || !TraceCandidateMove(Soldier, CandidatePath, Score)
            || Score <= BestScore || !CanUseMove(Soldier, CandidatePath))
            continue;
        BestPath = CandidatePath;
        BestScore = Score;
        BestUnit = Soldier;
        bSelected = true;
    }
    if (bSelected && MissionRecorder != none)
        MissionRecorder.Marker("objective_recovery_candidate", "unit=" $ BestUnit.ObjectID
            @ "score=" $ BestScore
            @ "end_x=" $ BestPath[BestPath.Length - 1].X
            @ "end_y=" $ BestPath[BestPath.Length - 1].Y
            @ "end_z=" $ BestPath[BestPath.Length - 1].Z
            @ "source=verified_native_blue_route");
    return bSelected;
}

/**
 * Compare this soldier's best verified blue route with the best squad proposal
 * seen so far. Return the path and score only as a provisional choice. Later
 * soldiers and planners still compete before dispatch. The trace distinguishes
 * a losing score from a same-turn revisit without running the planner twice.
 */
function bool ChooseCompetitiveReposition(XComGameState_Unit UnitState, float BestScore,
    out array<TTile> CandidatePath, out float Score, out int RemainingTempoCoverChecks,
    optional APX_ExplosiveCoverKnowledge ExplosionSnapshot)
{
    local int SupportedShots, ImprovedShots, SafeRoutes;
    local bool bProposed, bCompetitive, bMaterialShotGain;
    local string ScanReason;

    CandidatePath.Length = 0;
    bProposed = class'APX_RepositionPlanner'.static.ChooseMove(UnitState, CandidatePath,
        Score, RemainingTempoCoverChecks, ScanReason, SupportedShots, ImprovedShots, SafeRoutes, ExplosionSnapshot);
    if (bProposed)
    {
        // Spacing can justify a fresh blue endpoint while retaining the same
        // shot. Returning to a visited tile requires a materially better shot.
        bMaterialShotGain = ScanReason == "safe_move_and_shot_candidate";
        Score = ScoreDetonationMove(UnitState, CandidatePath, Score);
        TraceCandidateMove(UnitState, CandidatePath, Score);
        if (Score <= BestScore)
            ScanReason = "outscored_by_current_squad_action";
        else if (!CanUseMove(UnitState, CandidatePath, false, bMaterialShotGain, ScanReason))
            ScanReason = "destination_already_visited";
        else
            bCompetitive = true;
    }
    if (MissionRecorder != none && !UnitState.IsConcealed())
        MissionRecorder.Marker("offensive_reposition_scan", "unit=" $ UnitState.ObjectID
            @ "reason=" $ ScanReason @ "supported_native_shots=" $ SupportedShots
            @ "material_previews=" $ ImprovedShots @ "safe_native_paths=" $ SafeRoutes
            @ "proposed=" $ string(bProposed) @ "score=" $ Score @ "current_best=" $ BestScore
            @ "cover_checks_left=" $ RemainingTempoCoverChecks @ "future_native_shot=unverified");
    return bCompetitive;
}

/**
 * A real, approaching X4 timer must not be hidden by a remembered contact.
 * This only permits an extra candidate; current attacks and safer moves still
 * compete in the unchanged score/CanUseMove/CanUseAction selection.
 */
static function bool ShouldCompareTimedObjective(bool bBerserkerMission,
    bool bPlantOutstanding, int NativeTimerTurns, bool bUnitIsBerserker)
{
    return bBerserkerMission && bPlantOutstanding && bUnitIsBerserker
        && NativeTimerTurns > 0 && NativeTimerTurns <= 4;
}

/** Count the same able own units that can enter the decision's candidate loop.
 * This only divides an existing inspection allowance, not native action eligibility.
 */
function int CountRoutineContactUnits(int PlayerID)
{
    local XComGameState_Unit UnitState;
    local int Count;

    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', UnitState)
    {
        if (UnitState.GetAssociatedPlayerID() == PlayerID
            && UnitState.GetTeam() == eTeam_XCom && UnitState.IsAlive()
            && UnitState.GetMyTemplate() != none && !UnitState.GetMyTemplate().bIsCosmetic
            && UnitState.IsAbleToAct())
            ++Count;
    }
    return Count;
}

/** Preserve legacy reload competition when an acting local unit needs to
 * leave a harmful cloud or has the existing rescue exception with a native
 * XCOM evac zone. Query the zone once; unknown roster coverage also vetoes
 * the premium. This is context, NOT proof of a safe route or legal Evac.
 * No path search, AP changes, reserve read or action submission here.
 */
function bool HasSquadReloadPriorityVeto(int PlayerID)
{
    local XComGameState_Unit Soldier;
    local int Checked;
    local bool bHasEvacZone;

    if (`XCOMHISTORY == none || PlayerID <= 0)
        return true;
    bHasEvacZone = class'XComGameState_EvacZone'.static.GetEvacZone(eTeam_XCom) != none;
    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Soldier)
    {
        ++Checked;
        if (Checked > 256)
            return true;
        if (Soldier.GetAssociatedPlayerID() != PlayerID
            || Soldier.GetTeam() != eTeam_XCom || !Soldier.IsAlive()
            || Soldier.GetMyTemplate() == none || Soldier.GetMyTemplate().bIsCosmetic
            || !Soldier.IsAbleToAct())
            continue;
        if (class'APX_HazardKnowledge'.static.NeedsPoisonEscape(Soldier)
            || (bHasEvacZone && class'APX_MissionPlanner'.static.IsRescueEvacuation(Soldier)))
            return true;
    }
    return false;
}

/** Copy the current turn's blocked ordinary endpoints for this unit only.
 * Ordinary mission proposals have no verified post-reveal shot exception.
 * The planner applies this snapshot only in the non-emergency #146 context;
 * the final CanUseMove gate still decides whether any proposal may be sent.
 */
function CollectRoutineBlockedEndpoints(int UnitID, out array<TTile> BlockedEndpoints)
{
    local VisitedPosition Entry;

    BlockedEndpoints.Length = 0;
    foreach VisitedPositions(Entry)
    {
        if (Entry.UnitID == UnitID)
            BlockedEndpoints.AddItem(Entry.Tile);
    }
}

/**
 * Freeze only the mission path that is actually about to be submitted, after
 * the controller's endpoint gate and all competing action comparisons.
 * The evidence carries the counters at this path's evaluation; the final
 * global counters are recorded separately. Return the pre-dispatch detail
 * for the existing chosen result, without spending a recorder entry.
 */
function string BuildDispatchedMissionContact(XComGameState_Unit UnitState,
    const out array<TTile> Path, string Evidence, int RemainingTiles,
    int RemainingPairs, int RemainingLOS)
{
    local string Detail;

    if (UnitState == none || Path.Length < 2 || Evidence == "")
        return "";
    Detail = "unit=" $ UnitState.ObjectID
        @ "history=" $ `XCOMHISTORY.GetCurrentHistoryIndex()
        @ "steps=" $ (Path.Length - 1)
        @ "end_x=" $ Path[Path.Length - 1].X
        @ "end_y=" $ Path[Path.Length - 1].Y
        @ "end_z=" $ Path[Path.Length - 1].Z
        @ Evidence @ "global_tiles_left=" $ RemainingTiles
        @ "global_routine_pairs_left=" $ RemainingPairs
        @ "global_los_left=" $ RemainingLOS;
    `log("Dispatched mission contact|" $ Detail, true, 'AutoplayXCom2');
    return Detail;
}

/** Ordinary idle Overwatch is not a verified patrol setup or combat reaction.
 * Use the final context and actual score, never merely an ability name.
 */
static function bool IsRoutineOverwatchContext(bool bCombat, bool bPatrol,
    bool bStaging, int Preparations, bool bSafe)
{
    return !bCombat && !bPatrol && !bStaging && Preparations == 0 && bSafe;
}

/** Start the observation epoch on the native local player's decision only.
 * Resolve at most one previous window; a marker is independent of scoring.
 */
function RefreshRoutineOverwatch(int PlayerID, int Turn)
{
    if (RoutineOverwatch == none)
        RoutineOverwatch = new(self) class'APX_RoutineOverwatchEvidence';
    if (RoutineOverwatch.AdvanceWindow(`XCOMHISTORY, PlayerID, Turn)
        && MissionRecorder != none)
        MissionRecorder.QueueRoutineOverwatchMarker("routine_overwatch_window",
            "turn=" $ RoutineOverwatch.EvidenceTurn()
            @ "orders=" $ RoutineOverwatch.EvidenceOrders()
            @ "evidence=" $ RoutineOverwatch.Evidence()
            @ "streak=" $ RoutineOverwatch.Streak() $ RoutineOverwatch.WindowDetail());
}

/** Describe only the existing comparison; no extra action or path probe.
 * A score-rejected candidate did not necessarily execute its legality gate.
 */
static function string RoutineOverwatchDecisionReason(bool bHavePlan,
    float BestScore, int MeaningfulActions, bool bAutoEnd)
{
    if (bHavePlan && BestScore > 2.0)
        return "constructive_selected";
    if (MeaningfulActions == 0)
        return "no_plan";
    if (!bHavePlan)
    {
        if (bAutoEnd)
            return "existing_end_turn";
        return "auto_end_disabled";
    }
    return "existing_low_score_fallback";
}

/** Queue bounded diagnostics for emission after existing decision records.
 * The selected plan is proven by the existing competition, not by retesting
 * outscored candidates. Other planners are not claimed exhaustively legal.
 */
function RecordRoutineOverwatchDecision(int Turn, bool bHavePlan, float BestScore,
    const out array<string> MoveDiagnostics, int Omitted)
{
    local string Detail;
    if (RoutineOverwatch == none || MissionRecorder == none || !RoutineOverwatch.IsTracking())
        return;
    if (RoutineOverwatch.Streak() <= 0 && BestScore > 2.0)
        return;
    MissionRecorder.QueueRoutineOverwatchMarker("routine_overwatch_decision",
        "turn=" $ Turn @ "streak=" $ RoutineOverwatch.Streak()
        @ "evidence=" $ RoutineOverwatch.Evidence()
        @ "best_score=" $ BestScore @ "meaningful=" $ MeaningfulActionsThisTurn
        @ "reason=" $ RoutineOverwatchDecisionReason(bHavePlan, BestScore,
            MeaningfulActionsThisTurn, AutoEndTurn));
    // The existing NoPlan branch already reports the same movement details.
    // Do not queue a second set, or consume a slot ahead of autoplay_stop.
    if (MeaningfulActionsThisTurn > 0 && (!bHavePlan || BestScore <= 2.0))
    {
        foreach MoveDiagnostics(Detail)
        {
            MissionRecorder.QueueRoutineOverwatchMarker("routine_overwatch_move_scan",
                Detail @ "omitted=" $ Omitted);
        }
    }
}

/** Credit a stock Reload only when native cost projection retains enough
 * standard points for the measured exit's movement category. Custom or
 * unknown costs leave the reload in the ordinary comparison.
 */
function bool ReloadKeepsDetonationExit(XComGameState_Unit Soldier,
    XComGameState_Ability Ability, int ExitAP)
{
    local XComGameState_Ability Movement;
    local X2AbilityTemplate MoveTemplate;
    local X2AbilityCost_ActionPoints Cost;
    local int RetainedTotal, RetainedStandard;

    if (Ability == none || Ability.GetMyTemplateName() != 'Reload' || ExitAP <= 0)
        return false;
    Movement = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(
        Soldier.FindAbility('StandardMove').ObjectID));
    if (Movement == none)
        return false;
    MoveTemplate = Movement.GetMyTemplate();
    if (MoveTemplate == none || MoveTemplate.AbilityCosts.Length != 1)
        return false;
    Cost = X2AbilityCost_ActionPoints(MoveTemplate.AbilityCosts[0]);
    if (Cost == none || Cost.Class != class'X2AbilityCost_ActionPoints'
        || !Cost.bMoveCost || Cost.bFreeCost || Cost.bConsumeAllPoints
        || Cost.AllowedTypes.Find('standard') == INDEX_NONE)
        return false;
    return class'APX_CombatPlanner'.static.ReadReloadPointCost(Soldier, Ability,
        Ability.GetSourceWeapon(), RetainedTotal, RetainedStandard) >= 0
        && RetainedStandard >= ExitAP;
}

/** Capture one public snapshot and discard every retained path on entry.
 * Bind the snapshot to the actual committed frame, not just its index.
 */
function CaptureDetonationDecision(int PlayerID, int HistoryIndex, out array<StateObjectReference> VisibleEnemies)
{
    DetonationDecisionHistory = INDEX_NONE;
    RetainedDetonationMoves.Length = 0;
    DetonationCaptureHistory = `XCOMHISTORY;
    DetonationCaptureFrame = none;
    VisibleEnemies.Length = 0;
    if (DetonationCaptureHistory == none || DetonationCaptureHistory.GetCurrentHistoryIndex() != HistoryIndex)
        return;
    DetonationCaptureFrame = DetonationCaptureHistory.GetGameStateFromHistory(HistoryIndex);
    if (DetonationCaptureFrame == none)
        return;
    class'X2TacticalVisibilityHelpers'.static.GetAllVisibleEnemiesForPlayer(PlayerID, VisibleEnemies);
    if (DetonationHazards == none)
        DetonationHazards = new(self) class'APX_HazardKnowledge';
    if (DetonationHazards.CaptureDelayedThreats(PlayerID, VisibleEnemies)
        && `XCOMHISTORY == DetonationCaptureHistory
        && DetonationCaptureHistory.GetCurrentHistoryIndex() == HistoryIndex
        && DetonationCaptureHistory.GetGameStateFromHistory(HistoryIndex) == DetonationCaptureFrame)
        DetonationDecisionHistory = HistoryIndex;
}

/** A retained route is valid only in the precise committed observation epoch. */
function bool IsCurrentDetonationDecision(int HistoryIndex)
{
    return DetonationHazards != none && HistoryIndex != INDEX_NONE
        && DetonationDecisionHistory == HistoryIndex && DetonationCaptureHistory != none
        && DetonationCaptureFrame != none && `XCOMHISTORY == DetonationCaptureHistory
        && DetonationCaptureHistory.GetCurrentHistoryIndex() == HistoryIndex
        && DetonationCaptureHistory.GetGameStateFromHistory(HistoryIndex) == DetonationCaptureFrame;
}

/** Discard a stale comparison with one diagnostic tied to its old history.
 * Do not emit an exit comparison when there was no active snapshot.
 */
function bool CanCompareCurrentDetonationDecision(int HistoryIndex)
{
    local string Detail;

    if (IsCurrentDetonationDecision(HistoryIndex))
        return true;
    if (DetonationDecisionHistory != INDEX_NONE && MissionRecorder != none)
    {
        Detail = "history=" $ HistoryIndex
            @ "outcome=stale_history retained_exit=retained_exit_stale_history escape_selected=false";
        MissionRecorder.QueueRoutineOverwatchMarker("detonation_choice", Detail);
    }
    return false;
}

/** Save at most one observed complete positive-to-zero risk route per unit,
 * up to the existing eight-soldier exit comparison limit. Prefer the larger
 * ordinary score, retain first on a tie. No native query or legality claim.
 * Reset on the next capture, including after a Reload or ordinary move.
 */
function RememberDetonationMove(XComGameState_Unit Soldier, const out array<TTile> Path,
    float OrdinaryScore, float StartRisk, float EndRisk, int StartCoverage, int EndCoverage)
{
    local RetainedDetonationMove Entry;
    local int Index;

    if (Soldier == none || Path.Length < 2 || Path.Length > 64
        || Path[0] != Soldier.TileLocation || Path[Path.Length - 1] == Soldier.TileLocation
        || StartRisk <= 0.0 || EndRisk != 0.0 || StartCoverage <= 0 || EndCoverage <= 0
        || !IsCurrentDetonationDecision(DetonationDecisionHistory))
        return;
    Index = RetainedDetonationMoves.Find('UnitID', Soldier.ObjectID);
    if (Index != INDEX_NONE)
    {
        if (OrdinaryScore <= RetainedDetonationMoves[Index].OrdinaryScore)
            return;
        RetainedDetonationMoves[Index].Path = Path;
        RetainedDetonationMoves[Index].OrdinaryScore = OrdinaryScore;
        return;
    }
    if (RetainedDetonationMoves.Length >= 8)
        return;
    Entry.UnitID = Soldier.ObjectID;
    Entry.Path = Path;
    Entry.OrdinaryScore = OrdinaryScore;
    RetainedDetonationMoves.AddItem(Entry);
}

/** Compare exact ordered native tiles. A different rebuilt route has not
 * been verified as the retained path, even if its endpoint is identical.
 */
function bool SameDetonationPath(const out array<TTile> First, const out array<TTile> Second)
{
    local int Step;

    if (First.Length != Second.Length || First.Length < 2 || First.Length > 64)
        return false;
    for (Step = 0; Step < First.Length; ++Step)
    {
        if (First[Step] != Second[Step])
            return false;
    }
    return true;
}

/** Rebuild the already proposed endpoint once from the current native cache.
 * Require the exact retained path, current StandardMove, reachable endpoint,
 * measured positive cumulative costs within native AP and cache limits, and
 * the existing whole-path exposure/cover/concealment checks. No A* search.
 * The detailed reason supplements the original coarse rejection. A known
 * edge is formatted from the same native path without another cost or risk query.
 */
function bool VerifyRetainedDetonationPath(XComGameState_Unit Soldier,
    const out array<TTile> Path, out int RemainingConcealment, out int RemainingCover,
    out int ExitAP, out float MoveCost, out float ExtraRisk, out string Reason,
    optional APX_ExplosiveCoverKnowledge ExplosionSnapshot,
    optional out string RetainedDetail, optional out string RetainedEdge, optional float AvoidedBlast)
{
    local XGUnit Visualizer;
    local X2ReachableTilesCache Cache;
    local array<TTile> NativePath;
    local TTile Origin, Destination;
    local float Mobility, MaxCost, StepCost;
    local int Step, MaxAP, RejectStep;

    RetainedDetail = "";
    RetainedEdge = "";
    ExitAP = 0;
    MoveCost = 0.0;
    ExtraRisk = 0.0;
    Reason = "retained_exit_move_unavailable";
    if (Soldier == none || !Soldier.IsAbleToAct() || !class'APX_MissionPlanner'.static.HasLegalMove(Soldier))
        return false;
    MaxAP = Min(2, Soldier.NumActionPointsForMoving());
    if (MaxAP <= 0)
    {
        RetainedDetail = "no_move_ap";
        return false;
    }
    Reason = "retained_exit_path_identity";
    if (Path.Length < 2 || Path.Length > 64 || Path[0] != Soldier.TileLocation
        || Path[Path.Length - 1] == Soldier.TileLocation)
        return false;
    Reason = "retained_exit_inspection_budget";
    if (RemainingCover < Path.Length - 1)
    {
        RetainedDetail = "cover_budget";
        return false;
    }
    if (Soldier.IsConcealed() && RemainingConcealment <= 0)
    {
        RetainedDetail = "concealment_decision_budget";
        return false;
    }
    Reason = "retained_exit_cache_unavailable";
    Visualizer = XGUnit(Soldier.GetVisualizer());
    if (Visualizer == none || Visualizer.m_kReachableTilesCache == none)
        return false;
    Cache = Visualizer.m_kReachableTilesCache;
    Mobility = Visualizer.GetMobility();
    Cache.UpdateTileCacheIfNeeded();
    Cache.GetCacheOriginAndMaxCost(Origin, MaxCost);
    MaxCost = FMin(MaxCost, Mobility * float(MaxAP));
    if (Origin != Soldier.TileLocation)
        return false;
    if (MaxCost <= 0.0 || Mobility <= 0.0)
    {
        RetainedDetail = "unknown_cost";
        return false;
    }
    Destination = Path[Path.Length - 1];
    Reason = "retained_exit_endpoint_unreachable";
    if (!Cache.IsTileReachable(Destination)
        || !class'APX_MissionPlanner'.static.IsKnownCombatTile(Destination)
        || !class'APX_MissionPlanner'.static.IsSupportedCombatDestination(Soldier, Destination))
        return false;
    Reason = "retained_exit_native_path_rejected";
    if (!Cache.BuildPathToTile(Destination, NativePath))
    {
        RetainedDetail = "path_unavailable";
        return false;
    }
    if (!SameDetonationPath(Path, NativePath))
    {
        RetainedDetail = "path_changed";
        return false;
    }
    Reason = "retained_exit_cost_or_ap";
    for (Step = 1; Step < NativePath.Length; ++Step)
    {
        StepCost = Cache.GetPathCostToTile(NativePath[Step]);
        if (StepCost <= 0.0 || StepCost > MaxCost)
        {
            RetainedDetail = class'APX_MissionPlanner'.static.DetonationCostReason(StepCost, Mobility, MaxAP);
            RetainedEdge = class'APX_MissionPlanner'.static.DescribeDetonationStep(NativePath, Step, "retained");
            return false;
        }
    }
    ExitAP = class'APX_MissionPlanner'.static.ReadDetonationPathAP(Cache, NativePath, Mobility, MaxAP,
        RetainedDetail, RejectStep);
    if (ExitAP <= 0)
    {
        RetainedEdge = class'APX_MissionPlanner'.static.DescribeDetonationStep(NativePath, RejectStep, "retained");
        return false;
    }
    MoveCost = Cache.GetPathCostToTile(Destination);
    if (MoveCost <= 0.0 || MoveCost > MaxCost)
    {
        RetainedDetail = class'APX_MissionPlanner'.static.DetonationCostReason(MoveCost, Mobility, MaxAP);
        RetainedEdge = class'APX_MissionPlanner'.static.DescribeDetonationStep(NativePath, NativePath.Length - 1, "retained");
        return false;
    }
    Reason = "retained_exit_other_path_hazard";
    if (!class'APX_MissionPlanner'.static.CheckTimedObjectPath(Soldier, NativePath,
        ExtraRisk, RemainingConcealment, RemainingCover, ExplosionSnapshot, RetainedDetail, RejectStep, AvoidedBlast))
    {
        RetainedEdge = class'APX_MissionPlanner'.static.DescribeDetonationStep(NativePath, RejectStep, "retained");
        return false;
    }
    Reason = "retained_exit_path_verified";
    return true;
}

/** Try the one saved route for this exact soldier only when the ordinary
 * bounded exit scan found no path. Recheck all current outlines and the
 * committed frame after native verification, then use the normal exit score.
 * False publishes no usable path, AP or score. No cross-class result struct.
 */
function bool TryRetainedDetonationExit(XComGameState_Unit Soldier, int HistoryIndex,
    const out array<StateObjectReference> VisibleEnemies, out int RemainingConcealment,
    out int RemainingCover, out array<TTile> Path, out int ExitAP, out float Score, out string Reason,
    optional APX_ExplosiveCoverKnowledge ExplosionSnapshot,
    optional out string RetainedDetail, optional out string RetainedEdge)
{
    local array<TTile> CandidatePath;
    local int Index, CandidateAP;
    local float Relief, MoveCost, ExtraRisk, BestNow, BestAfter, LostAttack, Health;

    RetainedDetail = "";
    RetainedEdge = "";
    Path.Length = 0;
    ExitAP = 0;
    Score = -10000.0;
    Reason = "retained_exit_stale_history";
    if (!IsCurrentDetonationDecision(HistoryIndex))
        return false;
    Reason = "retained_exit_no_candidate";
    if (Soldier == none)
        return false;
    Index = RetainedDetonationMoves.Find('UnitID', Soldier.ObjectID);
    if (Index == INDEX_NONE)
        return false;
    CandidatePath = RetainedDetonationMoves[Index].Path;
    Reason = "retained_exit_path_identity";
    if (CandidatePath.Length < 2 || CandidatePath[0] != Soldier.TileLocation)
        return false;
    if (!DetonationHazards.CheckRetainedPsiExit(Soldier.TileLocation,
        CandidatePath[CandidatePath.Length - 1], Relief, Reason))
        return false;
    if (!VerifyRetainedDetonationPath(Soldier, CandidatePath, RemainingConcealment, RemainingCover,
        CandidateAP, MoveCost, ExtraRisk, Reason, ExplosionSnapshot, RetainedDetail, RetainedEdge, Relief))
        return false;
    Reason = "retained_exit_stale_history";
    if (!IsCurrentDetonationDecision(HistoryIndex))
        return false;
    if (!DetonationHazards.CheckRetainedPsiExit(Soldier.TileLocation,
        CandidatePath[CandidatePath.Length - 1], Relief, Reason))
        return false;
    Reason = "retained_exit_move_unavailable";
    if (!Soldier.IsAbleToAct() || !class'APX_MissionPlanner'.static.HasLegalMove(Soldier))
        return false;
    if (Soldier.NumActionPointsForMoving() < CandidateAP)
    {
        RetainedDetail = "ap_exceeded";
        return false;
    }
    if (!CanUseMove(Soldier, CandidatePath, true))
        return false;
    Health = Soldier.GetCurrentStat(eStat_HP) + Soldier.GetCurrentStat(eStat_ShieldHP);
    class'APX_MissionPlanner'.static.GetMoveAttackOptions(Soldier, VisibleEnemies, BestNow, BestAfter);
    LostAttack = BestNow - BestAfter;
    if (CandidateAP == 2)
        LostAttack = BestNow;
    Reason = "retained_exit_stale_history";
    if (!IsCurrentDetonationDecision(HistoryIndex))
        return false;
    Score = class'APX_MissionPlanner'.static.ScoreDetonationExit(Relief, Health, LostAttack, MoveCost, ExtraRisk);
    ExitAP = CandidateAP;
    Path = CandidatePath;
    Reason = "retained_exit_verified";
    return true;
}

/** Measure the uncapped increase in nominal-HP risk at the arrival tile.
 * A negative return denotes an unavailable snapshot. Partial origin coverage
 * cannot establish an increase. A positive destination subset is a lower bound.
 */
function float ReadDetonationMoveIncrease(XComGameState_Unit Soldier, const out array<TTile> Path,
    optional out float StartRisk, optional out float EndRisk,
    optional out int StartCoverage, optional out int EndCoverage)
{
    local float Damage;
    local int Centers;

    if (Soldier == none || Path.Length < 2 || !IsCurrentDetonationDecision(DetonationDecisionHistory))
        return -1.0;

    StartRisk = DetonationHazards.ReadDelayedRisk(Soldier.TileLocation, Damage, Centers, StartCoverage);
    EndRisk = DetonationHazards.ReadDelayedRisk(Path[Path.Length - 1], Damage, Centers, EndCoverage);
    if (StartCoverage == 0 || EndRisk < 0.0 || (EndRisk == 0.0 && EndCoverage == 0))
        return 0.0;
    return FMax(0.0, EndRisk - StartRisk);
}

/** Apply a bounded ranking penalty while retaining constructive scores, urgent
 * priorities and the existing route gates. Crossing the outline before the
 * detonation is still allowed when the arrival is legal.
 */
function float ScoreDetonationMove(XComGameState_Unit Soldier, const out array<TTile> Path,
    float BaseScore, optional bool bUrgent)
{
    local TTile End;
    local float StartRisk, EndRisk, Increase, Score;
    local int StartCoverage, EndCoverage;
    local string Outcome, Detail;

    Increase = ReadDetonationMoveIncrease(Soldier, Path, StartRisk, EndRisk, StartCoverage, EndCoverage);
    if (Increase < 0.0 || (StartRisk == 0.0 && EndRisk == 0.0 && StartCoverage > 0 && EndCoverage > 0))
        return BaseScore;

    RememberDetonationMove(Soldier, Path, BaseScore, StartRisk, EndRisk, StartCoverage, EndCoverage);
    End = Path[Path.Length - 1];
    Score = BaseScore;
    Outcome = "no_observed_increase";
    if (bUrgent)
        Outcome = "urgent_priority_retained";
    else if (StartCoverage == 0 || EndRisk < 0.0 || (EndRisk == 0.0 && EndCoverage == 0))
        Outcome = "unknown_coverage";
    else if (Increase > 0.0 && BaseScore > 2.0)
    {
        Score = class'APX_MissionPlanner'.static.ApplyConstructiveSoftPenalty(
            BaseScore, FMin(60.0, 8.0 * Increase));
        Outcome = "observed_increase";
    }
    if (MissionRecorder != none)
    {
        Detail = "unit=" $ Soldier.ObjectID
            @ "end_x=" $ End.X @ "end_y=" $ End.Y @ "end_z=" $ End.Z
            @ "risk_before=" $ StartRisk @ "risk_end=" $ EndRisk
            @ "coverage_before=" $ StartCoverage @ "coverage_end=" $ EndCoverage
            @ "base_score=" $ BaseScore @ "adjusted_score=" $ Score @ "outcome=" $ Outcome;
        MissionRecorder.QueueRoutineOverwatchMarker("detonation_move_rank", Detail);
    }
    return Score;
}

/** Rank and trace an ordinary candidate before comparing it with the current winner. */
function bool RankDetonationMove(XComGameState_Unit Soldier, const out array<TTile> Path, out float Score)
{
    Score = ScoreDetonationMove(Soldier, Path, Score);
    return TraceCandidateMove(Soldier, Path, Score);
}

/** A preparation move can supersede an already legal order if its measured
 * increase is no worse. Compare risk before ranking caps. A stationary order
 * adds zero movement exposure.
 */
function bool AllowsDetonationPreparation(XComGameState_Unit Soldier, const out array<TTile> Path,
    XComGameState_Unit ReferenceUnit, const out array<TTile> ReferencePath)
{
    local float Increase, ReferenceIncrease;
    local string Detail;

    Increase = ReadDetonationMoveIncrease(Soldier, Path);
    if (Increase <= 0.0)
        return true;
    ReferenceIncrease = FMax(0.0, ReadDetonationMoveIncrease(ReferenceUnit, ReferencePath));
    if (Increase > ReferenceIncrease && MissionRecorder != none)
    {
        Detail = "unit=" $ Soldier.ObjectID @ "risk_increase=" $ Increase
            @ "reference_increase=" $ ReferenceIncrease @ "outcome=preparation_rejected";
        MissionRecorder.QueueRoutineOverwatchMarker("detonation_preparation", Detail);
    }
    return Increase <= ReferenceIncrease;
}

/** Read the one-based contact slot from the selected route's current snapshot evidence. */
static function int RevealedOpeningSlot(string Evidence)
{
    local int KeyIndex, Separator;
    local string SlotText;

    if (InStr(Evidence, "status=1 reason=revealed_native_geometry_los ") != 0)
        return 0;
    KeyIndex = InStr(Evidence, " opening_slot=");
    if (KeyIndex == INDEX_NONE)
        return 0;
    SlotText = Mid(Evidence, KeyIndex + Len(" opening_slot="));
    Separator = InStr(SlotText, " ");
    if (Separator != INDEX_NONE)
        SlotText = Left(SlotText, Separator);
    return int(SlotText);
}

/** Price only the already selected object shot against this soldier's
 * own legal movement candidate. No delayed action is queued.
 */
private function float RetreatBeforeBlast(APX_AidExposure PullView, APX_ExplosiveCoverKnowledge ExplosionSnapshot,
    XComGameState_Unit Soldier,
    AvailableAction Action, int Slot, const out array<TTile> Path)
{
    local int SurvivorID;
    local float Relief;
    local array<name> Points;

    if (PullView == none || ExplosionSnapshot == none || ExplosionSnapshot.Environment == none)
        return 0.0;
    SurvivorID = ExplosionSnapshot.Environment.SurvivingOccupant(Soldier.ObjectID,
        Action.AbilityObjectRef.ObjectID, Slot);
    if (SurvivorID <= 0 || Soldier.ActionPoints.Length != 2 || Soldier.NumActionPoints('standard') != 2
        || !class'APX_LastSoldier'.static.IsAlone(Soldier)
        || class'APX_LastSoldier'.static.PriorityReason(Soldier, false) != "clear"
        || !class'APX_AidTiming'.static.IsBlue(Soldier, Path)
        || !class'APX_MissionPlanner'.static.ActionPointsAfterBlueMove(Soldier, Points)
        || Points.Length != 1 || Points[0] != 'standard')
        return 0.0;
    Relief = PullView.IsolationRelief(Soldier, Path, SurvivorID);
    if (Relief > 0.0 && MissionRecorder != none)
        MissionRecorder.Marker("isolation_relief", "unit=" $ Soldier.ObjectID @ "survivor=" $ SurvivorID
            @ "bonus=" $ Relief);
    return Relief;
}

/** Never let a quiet, stationary turn repeat a formation delay on
 * the next turn. Rewinds and other owners do not inherit that cooldown.
 */
private function bool CanDelayEntry(int OwnerID, int Turn)
{
    return EntryDelayOwner != OwnerID || EntryDelayTurn != Turn - 1;
}

/** Compare the existing scout route against one stationary self order.
 * A fresh, decision-local planner owns the read-only offers and diagnostics. */
private function bool ChooseRevealedContactReaction(XComGameState_Unit Opener,
    const out array<StateObjectReference> ContactUnits, int ContactSlot, int HistoryIndex,
    out int RemainingLOS, APX_SquadPlanner Opening)
{
    local XComGameState_Unit Enemy, Soldier;
    local int Scanned;

    Opening.ContactDriver = self;
    Opening.ContactHistory = HistoryIndex;
    Opening.ContactOwner = Opener.GetAssociatedPlayerID();
    Opening.ContactBudget = Max(0, Min(12, RemainingLOS));
    Opening.ContactGate = "contact";
    if (ContactSlot < 1 || ContactSlot > ContactUnits.Length)
        return false;
    Opening.ContactEnemy = ContactUnits[ContactSlot - 1].ObjectID;
    Opening.ContactScout = Opener.ObjectID;
    if (bRevealedContactPrepared && PreparedScout == Opening.ContactScout
        && PreparedObserver == Opening.ContactEnemy && PreparedOwner == Opening.ContactOwner)
    {
        Opening.ContactGate = "spent";
        return false;
    }
    if (!CurrentFireDecision(HistoryIndex, Opening.ContactOwner))
    {
        Opening.ContactGate = "changed";
        return false;
    }
    Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Opening.ContactEnemy));
    if (Enemy == none || !Enemy.IsAlive() || Enemy.IsIncapacitated() || Enemy.bRemoved || Enemy.bRemovedFromPlay
        || Enemy.IsCivilian() || !Opener.IsEnemyUnit(Enemy)
        || class'APX_CombatPlanner'.static.IsReclaimableControlledSquadmate(Opener, Enemy))
        return false;
    if (Opening.ContactBudget == 0)
    {
        Opening.ContactGate = "budget";
        return false;
    }
    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Soldier)
    {
        if (++Scanned > 96)
        {
            Opening.IncompleteContactRoster();
            return false;
        }
        if (class'APX_SquadPlanner'.static.IsLocalSoldier(Soldier, Opening.ContactOwner)
            && Soldier.ObjectID != Opener.ObjectID)
            Opening.CollectContactPartner(Soldier, Enemy);
    }
    return Opening.CompareContactArms(Enemy, RemainingLOS);
}

/** Flag a current native hazard or known delayed damage on the soldier tile. */
function bool HasAmbushStationaryHazard(XComGameState_Unit Soldier)
{
    local int Centers, Coverage;
    local float Damage;

    return class'APX_HazardKnowledge'.static.HasBlockingHazard(Soldier, Soldier.TileLocation)
        || (DetonationHazards != none && DetonationDecisionHistory == `XCOMHISTORY.GetCurrentHistoryIndex()
            && DetonationHazards.ReadDelayedRisk(Soldier.TileLocation, Damage, Centers, Coverage) > 0.0);
}

/** Let urgency, forced contact, or an exhausted setup window retain the already legal opening. */
function string AmbushOpeningReason(XComGameState_Unit Opener, bool bCompleteSnapshot,
    bool bUrgentHeal, bool bReadyObjective, int CivilianMargin)
{
    local name Phase;

    if (bUrgentHeal || bReadyObjective || CivilianMargin >= 0
        || class'APX_MissionPlanner'.static.HasActiveMissionDeadline()
        || class'APX_MissionPlanner'.static.HasBleedingSquadmate(Opener)
        || class'APX_MissionPlanner'.static.ShouldEvacuate(Opener)
        || HasAmbushStationaryHazard(Opener))
        return "pressure";
    Phase = PatrolAmbushPlanner.CurrentPhase();
    if (Phase == 'contact' || Phase == 'open')
        return "forced_contact";
    if ((Phase == 'abort' && PatrolAmbushPlanner.CurrentGroupID() > 0)
        || !class'APX_SquadPlanner'.static.CanPrepare(true, true, AmbushPreparationActions,
            Clamp(class'APX_SquadPlanner'.default.MaxPreparationActionsPerTurn, 0, 12)))
        return "window_closed";
    if (!bCompleteSnapshot)
        return "incomplete_contact";
    return "";
}

/** Compare nominal grenade relief with the current legal candidate, including
 * Hunker Down when the same soldier is about to use it. Its normal defensive
 * value is retained. The candidate must still pass the ordinary visit gate.
 */
function bool CompareControlledGrenadeMove(XComGameState_Unit Soldier, APX_ControlledGrenadeThreat Forecast,
    const out array<StateObjectReference> VisibleEnemies, float WinningScore, int WinningAbilityID,
    out int RemainingConcealment, out int RemainingCover, out array<TTile> Path, out float Score,
    optional APX_ExplosiveCoverKnowledge ExplosionSnapshot)
{
    local XComGameState_Ability Ordinary;
    local array<TTile> BlockedEndpoints;
    local float Before, After;
    local bool bCompetitive;
    local string Outcome, Detail;

    Before = Forecast.EstimateRisk(Soldier.ObjectID, Soldier.TileLocation);
    if (Before <= 0.0)
        return false;
    After = -1.0;
    Outcome = "no_verified_improvement";
    CollectRoutineBlockedEndpoints(Soldier.ObjectID, BlockedEndpoints);
    if (class'APX_MissionPlanner'.static.ChooseControlledGrenadeDispersal(Soldier, Forecast,
        Before, VisibleEnemies, BlockedEndpoints, RemainingConcealment, RemainingCover, Path, Score, ExplosionSnapshot))
    {
        After = Forecast.EstimateRisk(Soldier.ObjectID, Path[Path.Length - 1]);
        Outcome = "existing_order_preferred";
        if (After >= 0.0 && After < Before && Score > WinningScore && CanUseMove(Soldier, Path)
            && AllowsDetonationPreparation(Soldier, Path, none, Path))
        {
            bCompetitive = TraceCandidateMove(Soldier, Path, Score);
            if (bCompetitive)
                Outcome = "move_competes";
        }
    }
    if (MissionRecorder != none)
    {
        Detail = "unit=" $ Soldier.ObjectID @ "certainty=nominal_geometry readiness=unknown"
            @ "risk_before=" $ Before @ "risk_after=" $ After
            @ "order_score=" $ WinningScore @ "move_score=" $ Score @ "outcome=" $ Outcome;
        if (WinningAbilityID > 0)
        {
            Ordinary = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(WinningAbilityID));
            if (Ordinary != none)
                Detail = Detail @ "ability=" $ string(Ordinary.GetMyTemplateName());
        }
        MissionRecorder.Marker("controlled_grenade_comparison", Detail);
    }
    return bCompetitive && Forecast.IsCurrent();
}

/** Compare nominal damage with current living HP and shield. A ranking
 * premium for overlapping fields is never damage. Protect emergency
 * rescue and high-priority interactions when considering the winning actor.
 */
static function bool NeedsLastExitCheck(bool bUrgentRescue, float OrderScore,
    int Coverage, float Damage, float Health, float Shield)
{
    return !bUrgentRescue && OrderScore < 140.0 && Coverage > 0
        && Health > 0.0 && Shield >= 0.0 && Damage >= Health + Shield;
}

/** Project the winning order on the selected soldier's own movement types.
 * A provisional move is at risk only if its actual endpoint is also lethal.
 * Return -2 for a known nonlethal endpoint, -1 on unsupported data and
 * zero only when no movement point survives.
 */
function int RemainingDetonationMovement(XComGameState_Unit Soldier, XComGameState_Ability Ability,
    bool bMove, const out array<TTile> PlannedPath)
{
    local XComGameState_Ability Movement;
    local X2AbilityCost_ActionPoints MoveCost;
    local XGUnit Visualizer;
    local X2ReachableTilesCache Cache;
    local TTile Origin;
    local int Centers, Coverage, Available, Spent;
    local float Risk, Damage, Mobility, MaxCost;

    Movement = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(
        Soldier.FindAbility('StandardMove').ObjectID));
    if (Movement == none || Movement.bRemoved || Movement.OwnerStateObject.ObjectID != Soldier.ObjectID
        || Movement.GetMyTemplate() == none || Movement.GetMyTemplate().AbilityCosts.Length != 1)
        return -1;
    MoveCost = X2AbilityCost_ActionPoints(Movement.GetMyTemplate().AbilityCosts[0]);
    if (!class'APX_BindReload'.static.ValidCost(MoveCost, true))
        return -1;
    if (!bMove)
    {
        if (Ability == none)
            return -1;
        return class'APX_CombatPlanner'.static.MovePointsAfterExitOrder(Soldier, Ability, MoveCost);
    }
    if (PlannedPath.Length < 2 || PlannedPath.Length > 64 || PlannedPath[0] != Soldier.TileLocation)
        return -1;
    Risk = DetonationHazards.ReadDelayedRisk(PlannedPath[PlannedPath.Length - 1], Damage, Centers, Coverage);
    if (Risk < 0.0 || Coverage <= 0 || Damage < 0.0)
        return -1;
    if (Damage < Soldier.GetCurrentStat(eStat_HP) + Soldier.GetCurrentStat(eStat_ShieldHP))
        return -2;
    Available = Soldier.NumActionPointsForMoving();
    Visualizer = XGUnit(Soldier.GetVisualizer());
    if (Available < 1 || Available > 2 || Visualizer == none || Visualizer.m_kReachableTilesCache == none)
        return -1;
    Cache = Visualizer.m_kReachableTilesCache;
    Cache.GetCacheOriginAndMaxCost(Origin, MaxCost);
    Mobility = Visualizer.GetMobility();
    if (Origin != Soldier.TileLocation || Mobility <= 0.0 || MaxCost <= 0.0)
        return -1;
    Spent = class'APX_MissionPlanner'.static.ReadDetonationPathAP(Cache, PlannedPath, Mobility, Available, , , MaxCost);
    if (Spent <= 0)
        return -1;
    return Available - Spent;
}

/** Spend one extra bounded sample on the current order only. Exclude the
 * retained endpoint even if its native rebuild failed. Recheck the frame
 * and movement permission before publishing the proposal. No dispatch here.
 */
function bool TryLastDetonationExit(XComGameState_Unit Soldier, int HistoryIndex,
    const out array<StateObjectReference> VisibleEnemies, float Risk, out array<TTile> Untried,
    out int RemainingConcealment, out int RemainingCover, out array<TTile> Path,
    out int ExitAP, out float Score, out string Reason, APX_ExplosiveCoverKnowledge ExplosionSnapshot,
    float BestNow, float BestAfter)
{
    local int Index, Step, CandidateAP;
    local array<TTile> CandidatePath;
    local float CandidateScore;
    local string LimitReason, Edge;

    Reason = "stale_history";
    if (!IsCurrentDetonationDecision(HistoryIndex))
        return false;
    Reason = "cover_budget";
    if (RemainingCover <= 0)
        return false;
    Reason = "concealment_decision_budget";
    if (Soldier.IsConcealed() && RemainingConcealment <= 0)
        return false;
    Reason = "no_alternative";
    if (Untried.Length == 0 || Untried.Length > 12)
        return false;
    Index = RetainedDetonationMoves.Find('UnitID', Soldier.ObjectID);
    if (Index != INDEX_NONE)
    {
        Step = RetainedDetonationMoves[Index].Path.Length - 1;
        if (Step > 0)
            Untried.RemoveItem(RetainedDetonationMoves[Index].Path[Step]);
    }
    if (Untried.Length == 0)
        return false;
    if (!class'APX_MissionPlanner'.static.ChooseDetonationExit(Soldier, DetonationHazards, Risk,
        VisibleEnemies, RemainingConcealment, RemainingCover, CandidatePath, CandidateAP, CandidateScore,
        ExplosionSnapshot, Reason, LimitReason, Edge, Untried, false, true, BestNow, BestAfter))
    {
        if (LimitReason != "uncapped")
            Reason = Reason @ "last_limit=" $ LimitReason;
        return false;
    }
    Reason = "move_unavailable";
    if (!IsCurrentDetonationDecision(HistoryIndex) || CandidateAP <= 0
        || Soldier.NumActionPointsForMoving() < CandidateAP || !Soldier.IsAbleToAct()
        || !class'APX_MissionPlanner'.static.HasLegalMove(Soldier) || !CanUseMove(Soldier, CandidatePath, true))
        return false;
    Path = CandidatePath;
    ExitAP = CandidateAP;
    Score = CandidateScore;
    Reason = "verified";
    return true;
}

/** Compare one bounded set of exits against the current winning order. The
 * original order loses value for staying in a measured field if its soldier
 * actually has an exit. If the bounded search fails, verify one retained
 * native path for that soldier before spending AP. Only observed relief
 * and a verified pre-exit Reload retain value. Source death is no relief proof.
 * An urgent rescue keeps its current order. True replaces just the winning
 * unit, score and path. Caller handles flags.
 */
function bool CompareDetonationExits(int PlayerID, int HistoryIndex,
    const out array<StateObjectReference> VisibleEnemies, bool bMove,
    int AbilityID, out XComGameState_Unit BestUnit, out array<TTile> BestPath,
    out float BestScore, out int RemainingConcealment, optional bool bUrgentRescue,
    optional APX_ExplosiveCoverKnowledge ExplosionSnapshot)
{
    local XComGameState_Unit Soldier, ExitUnit;
    local XComGameState_Ability OrdinaryAbility;
    local array<TTile> Path, ExitPath, Untried;
    local array<string> Evidence;
    local TTile Start, End;
    local float Risk, EndRisk, Damage, EndDamage, Score, ExitScore, OrdinaryScore, OrdinaryRelief, ChosenRelief;
    local int Inspected, ExitAP, RemainingCover, Index, StartCenters, EndCenters, StartCoverage, EndCoverage;
    local string Outcome, Detail, Ordinary, Confidence, RetainedReason;
    local string ScanReason, ScanLimit, ScanEdge, RetainedDetail, RetainedEdge, RouteDetail;
    local string LastReason;
    local float BestNow, BestAfter;
    local int RemainingMove;
    local bool bSelectExit, bFound, bRetainedFound, bCheckLast;

    if (!CanCompareCurrentDetonationDecision(HistoryIndex))
        return false;
    OrdinaryScore = BestScore;
    Ordinary = "none";
    if (bMove)
        Ordinary = "move";
    else if (AbilityID > 0)
    {
        OrdinaryAbility = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(AbilityID));
        if (OrdinaryAbility != none)
            Ordinary = string(OrdinaryAbility.GetMyTemplateName());
    }
    ExitScore = -10000.0;
    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Soldier)
    {
        if (Soldier.GetAssociatedPlayerID() != PlayerID || Soldier.GetTeam() != eTeam_XCom
            || !Soldier.IsAlive() || Soldier.bRemoved || Soldier.bRemovedFromPlay
            || Soldier.IsCivilian() || Soldier.GetMyTemplate() == none
            || Soldier.GetMyTemplate().bIsCosmetic)
            continue;
        if (Inspected >= 8)
            break;
        ++Inspected;
        Start = Soldier.TileLocation;
        Risk = DetonationHazards.ReadDelayedRisk(Start, Damage, StartCenters, StartCoverage);
        if (Risk == 0.0 && StartCoverage > 0)
            continue;
        Outcome = "unknown_outline";
        End = Start;
        EndRisk = Risk;
        EndDamage = Damage;
        EndCenters = StartCenters;
        EndCoverage = StartCoverage;
        ExitAP = 0;
        Score = -10000.0;
        RemainingCover = 24;
        RetainedReason = "retained_exit_not_checked";
        ScanReason = "not_checked";
        ScanLimit = "uncapped";
        ScanEdge = "";
        RetainedDetail = "";
        RetainedEdge = "";
        LastReason = "not_needed";
        bFound = false;
        bRetainedFound = false;
        if (Risk > 0.0)
        {
            Outcome = "no_path";
            if (Soldier.NumActionPointsForMoving() == 0)
            {
                Outcome = "no_move_ap";
                ScanReason = "no_move_ap";
            }
            else
            {
                bCheckLast = Soldier == BestUnit && NeedsLastExitCheck(bUrgentRescue, BestScore,
                    StartCoverage, Damage, Soldier.GetCurrentStat(eStat_HP), Soldier.GetCurrentStat(eStat_ShieldHP))
                    && (bMove || OrdinaryAbility == none
                        || !class'APX_MissionPlanner'.static.IsObjectiveAbility(OrdinaryAbility.GetMyTemplateName()));
                bFound = class'APX_MissionPlanner'.static.ChooseDetonationExit(Soldier,
                    DetonationHazards, Risk, VisibleEnemies, RemainingConcealment, RemainingCover,
                    Path, ExitAP, Score, ExplosionSnapshot, ScanReason, ScanLimit, ScanEdge, Untried, bCheckLast,
                    false, BestNow, BestAfter);
                if (bFound && !CanUseMove(Soldier, Path, true))
                {
                    ScanReason = "move_unavailable";
                    bFound = false;
                }
                if (!bFound)
                {
                    bRetainedFound = TryRetainedDetonationExit(Soldier, HistoryIndex, VisibleEnemies,
                        RemainingConcealment, RemainingCover, Path, ExitAP, Score, RetainedReason, ExplosionSnapshot,
                        RetainedDetail, RetainedEdge);
                    bFound = bRetainedFound;
                }
                if (!bFound && bCheckLast && IsCurrentDetonationDecision(HistoryIndex))
                {
                    LastReason = "cost_unknown";
                    RemainingMove = RemainingDetonationMovement(Soldier, OrdinaryAbility, bMove, BestPath);
                    if (RemainingMove == -2)
                        LastReason = "planned_nonlethal";
                    else if (RemainingMove > 0)
                        LastReason = "move_retained";
                    else if (RemainingMove == 0)
                        bFound = TryLastDetonationExit(Soldier, HistoryIndex, VisibleEnemies, Risk, Untried,
                            RemainingConcealment, RemainingCover, Path, ExitAP, Score, LastReason, ExplosionSnapshot,
                            BestNow, BestAfter);
                }
            }
            if (bFound)
            {
                End = Path[Path.Length - 1];
                EndRisk = DetonationHazards.ReadDelayedRisk(End, EndDamage, EndCenters, EndCoverage);
                Outcome = "compete";
                ChosenRelief = Risk - EndRisk;
                if (EndCoverage == 0)
                    ChosenRelief *= 0.75;
                if (Soldier == BestUnit)
                {
                    if (bMove && BestPath.Length > 1
                        && (!bRetainedFound || SameDetonationPath(BestPath, Path))
                        && DetonationHazards.CanReduceDelayedRisk(BestPath[BestPath.Length - 1], Risk, OrdinaryRelief)
                        && OrdinaryRelief >= ChosenRelief)
                        Outcome = "planned_exit";
                    else if (!bMove && EndRisk == 0.0 && EndCoverage > 0
                        && ReloadKeepsDetonationExit(Soldier, OrdinaryAbility, ExitAP))
                        Outcome = "reload_retains_exit";
                    else if (!bUrgentRescue && BestScore < 140.0) // Preserve the native emergency heal/stabilize priorities.
                        OrdinaryScore -= FMin(40.0, Risk * 6.0);
                }
                if (Outcome == "compete" && Score > ExitScore)
                {
                    ExitScore = Score;
                    ExitPath = Path;
                    ExitUnit = Soldier;
                }
            }
        }
        Confidence = "native_outline_only";
        if (StartCoverage == 0 || EndCoverage == 0)
            Confidence = "unknown_coverage";
        RouteDetail = DescribeDetonationRejection(ScanReason, ScanLimit, ScanEdge,
            RetainedDetail, RetainedEdge, bFound);
        Evidence.AddItem("unit=" $ Soldier.ObjectID @ "ap_before=" $ Soldier.NumActionPointsForMoving()
            @ "escape_ap=" $ ExitAP @ "estimated_damage=" $ Damage @ "endpoint_damage=" $ EndDamage
            @ "start_x=" $ Start.X @ "start_y=" $ Start.Y @ "start_z=" $ Start.Z
            @ "end_x=" $ End.X @ "end_y=" $ End.Y @ "end_z=" $ End.Z
            @ "risk_before=" $ Risk @ "risk_end=" $ EndRisk
            @ "pinions_centers_before=" $ StartCenters @ "pinions_centers_end=" $ EndCenters
            @ "exit_score=" $ Score @ "outcome=" $ Outcome @ "confidence=" $ Confidence
            @ "retained_exit=" $ RetainedReason $ RouteDetail @ "last_exit=" $ LastReason);
    }
    if (!CanCompareCurrentDetonationDecision(HistoryIndex))
        return false;
    bSelectExit = !bUrgentRescue && ExitUnit != none && ExitScore > FMax(2.0, OrdinaryScore);
    if (MissionRecorder != none)
    {
        Detail = "ordinary=" $ Ordinary @ "ordinary_score=" $ BestScore
            @ "adjusted_score=" $ OrdinaryScore @ "escape_selected=" $ string(bSelectExit)
            @ "urgent_rescue=" $ string(bUrgentRescue);
        if (bSelectExit)
            Detail = Detail @ "selected_unit=" $ ExitUnit.ObjectID;
        for (Index = 0; Index < Evidence.Length; ++Index)
            MissionRecorder.QueueRoutineOverwatchMarker("detonation_choice", Evidence[Index] @ Detail);
    }
    if (bSelectExit)
    {
        BestUnit = ExitUnit;
        BestScore = ExitScore;
        BestPath = ExitPath;
    }
    return bSelectExit;
}

/** Append compact evidence to one existing marker. Prefer the first checked
 * scan edge to a retained edge and suppress every example after success.
 */
static function string DescribeDetonationRejection(string ScanReason, string ScanLimit,
    string ScanEdge, string RetainedDetail, string RetainedEdge, bool bFound)
{
    local string Detail;

    Detail = " scan_reason=" $ ScanReason;
    if (ScanLimit != "uncapped")
        Detail = Detail @ "scan_limit=" $ ScanLimit;
    if (RetainedDetail != "")
        Detail = Detail @ "retained_detail=" $ RetainedDetail;
    if (bFound)
        return Detail;
    if (ScanEdge != "")
        return Detail $ ScanEdge;
    return Detail $ RetainedEdge;
}

/** Consume one pre-stop probe for this player and committed history frame.
 * Neither stopping the controller nor toggling it grants another probe.
 */
function bool ClaimSweepStopProbe(int PlayerID, int HistoryIndex)
{
    local XComGameStateHistory History;
    local XComGameState Frame;

    History = `XCOMHISTORY;
    if (!bEnabled || PlayerID <= 0 || History == none || History.GetCurrentHistoryIndex() != HistoryIndex)
        return false;
    Frame = History.GetGameStateFromHistory(HistoryIndex);
    if (Frame == none || (SweepProbeHistory == History && SweepProbeFrame == Frame
        && SweepProbeIndex == HistoryIndex && SweepProbePlayerID == PlayerID))
        return false;
    SweepProbeHistory = History;
    SweepProbeFrame = Frame;
    SweepProbeIndex = HistoryIndex;
    SweepProbePlayerID = PlayerID;
    return true;
}

/** Keep the original alternate-query owner and up to five distinct partners.
 * A partner must have received native false for the same primary tile.
 * A rejected valid path is never a reason to expand the local search.
 */
private static function RememberSweepOption(out array<SweepRecoveryOption> Options,
    XComGameState_Unit Soldier, TTile FailedGoal, TTile MarkerGoal, string FirstReason)
{
    local SweepRecoveryOption Entry;

    if (Soldier == none || Options.Length >= 6)
        return;
    if (Options.Length > 0 && (FirstReason != "sweep_native_path_unavailable"
        || Options[0].FirstReason != FirstReason || Options[0].FailedGoal != FailedGoal))
        return;
    foreach Options(Entry)
    {
        if (Entry.Soldier.ObjectID == Soldier.ObjectID)
            return;
    }
    Entry.Soldier = Soldier;
    Entry.FailedGoal = FailedGoal;
    Entry.MarkerGoal = MarkerGoal;
    Entry.FirstReason = FirstReason;
    Options.AddItem(Entry);
}

/** Fail closed if manual OFF, a reload or a new history frame invalidated the claim. */
private function bool SweepClaimCurrent(int PlayerID, int HistoryIndex)
{
    return bEnabled && SweepProbePlayerID == PlayerID && SweepProbeIndex == HistoryIndex
        && SweepProbeHistory != none && `XCOMHISTORY == SweepProbeHistory
        && SweepProbeHistory.GetCurrentHistoryIndex() == HistoryIndex
        && SweepProbeHistory.GetGameStateFromHistory(HistoryIndex) == SweepProbeFrame;
}

/** Record the actual actor and work left across this frame's attempts. */
private function TraceSweepOption(SweepRecoveryOption Entry, int HistoryIndex, string Reason,
    string QueryDiagnostic, int SamplesLeft, int ProbesLeft)
{
    local string Detail;

    if (MissionRecorder == none)
        return;
    Detail = "unit=" $ Entry.Soldier.ObjectID @ "history=" $ HistoryIndex
        @ "first_goal_x=" $ Entry.FailedGoal.X @ "first_goal_y=" $ Entry.FailedGoal.Y
        @ "first_goal_z=" $ Entry.FailedGoal.Z @ "first_outcome=" $ Entry.FirstReason
        @ "outcome=" $ Reason @ QueryDiagnostic
        @ "sweep_samples_left=" $ SamplesLeft @ "sweep_probes_left=" $ ProbesLeft;
    MissionRecorder.QueueRoutineOverwatchMarker("sweep_stop_alternative", Detail);
}

/** Report each sampled soldier once, in squad order. The remaining
 * totals include any deferred probes attributed to that same soldier.
 */
private function TraceSweepTrials(const out array<SweepRecoveryOption> Options,
    const out array<APX_MissionPlanner> Trials, int HistoryIndex)
{
    local int Index, SamplesLeft, ProbesLeft;

    SamplesLeft = 48;
    ProbesLeft = 6;
    for (Index = 0; Index < Trials.Length; ++Index)
    {
        SamplesLeft -= Trials[Index].SweepSampled;
        ProbesLeft -= Trials[Index].SweepProbed;
        TraceSweepOption(Options[Index], HistoryIndex, Trials[Index].SweepOutcome,
            Trials[Index].DescribeSweepTrial(), SamplesLeft, ProbesLeft);
    }
}

/** One extra long query, one shared local search. Probe ordinary
 * paths for the whole squad before spending unused work on short
 * progress. All decisions share the original claim and safety budgets.
 */
function bool TrySweepAlternativeBeforeStop(const out array<SweepRecoveryOption> Options,
    int PlayerID, int HistoryIndex, int CurrentTurn,
    const out array<StateObjectReference> ContactUnits, const out array<StateObjectReference> ContactInteractives,
    bool bContactSnapshotComplete, string ContactSnapshotReason, APX_ExplosiveCoverKnowledge ExplosionSnapshot,
    out int RemainingContactDetectors, out int RemainingContactTiles, out int RemainingContactLOS,
    out int RemainingTempoCoverChecks, out int RemainingConcealmentChecks,
    out array<TTile> Path, out float Score, out string Evidence,
    out XComGameState_Unit SelectedSoldier, out TTile SelectedMarker, out array<int> RiskActors)
{
    local array<TTile> BlockedEndpoints, FailedSweepGoal, SharedRetryGoal;
    local string Reason;
    local array<APX_MissionPlanner> Trials;
    local APX_MissionPlanner Planner;
    local APX_HazardKnowledge LocalHazards;
    local SweepRecoveryOption Entry;
    local int Phase, Index, SamplesLeft, ProbesLeft, StepsLeft, SoldiersLeft;
    local bool bFound;

    Path.Length = 0;
    Score = 0.0;
    Evidence = "";
    SelectedSoldier = none;
    RiskActors.Length = 0;
    if (Options.Length == 0)
        return false;
    if (!ClaimSweepStopProbe(PlayerID, HistoryIndex))
    {
        TraceSweepOption(Options[0], HistoryIndex, "sweep_retry_unchanged_or_stale_history",
            "sweep_query=not_checked", 0, 0);
        return false;
    }
    if (DetonationDecisionHistory == HistoryIndex)
        LocalHazards = DetonationHazards;
    StepsLeft = 0;
    SamplesLeft = 48;
    ProbesLeft = 6;
    for (Phase = 0; Phase < 2; ++Phase)
    {
        for (Index = 0; Index < Options.Length; ++Index)
        {
            if (!SweepClaimCurrent(PlayerID, HistoryIndex) || ProbesLeft <= 0)
                break;
            Entry = Options[Index];
            if (Phase == 0)
            {
                if (SamplesLeft <= 0)
                    break;
                Planner = new(self) class'APX_MissionPlanner';
                Trials.AddItem(Planner);
                SoldiersLeft = Options.Length - Index;
                CollectRoutineBlockedEndpoints(Entry.Soldier.ObjectID, BlockedEndpoints);
            }
            else
            {
                if (Index >= Trials.Length)
                    break;
                Planner = Trials[Index];
                if (!Planner.HasSweepSteps())
                    continue;
                SoldiersLeft = StepsLeft;
                StepsLeft -= 1;
                BlockedEndpoints.Length = 0;
            }
            FailedSweepGoal.Length = 0;
            FailedSweepGoal.AddItem(Entry.FailedGoal);
            if (Planner.ChooseSweepStopAlternative(Entry.Soldier, Entry.MarkerGoal,
                FailedSweepGoal, BlockedEndpoints, ContactUnits, ContactInteractives, bContactSnapshotComplete,
                ContactSnapshotReason, RouteTempo, CurrentTurn, ExplosionSnapshot, RemainingContactDetectors,
                RemainingContactTiles, RemainingContactLOS, RemainingTempoCoverChecks, RemainingConcealmentChecks,
                Path, Score, Evidence, Reason, SharedRetryGoal, SoldiersLeft,
                SamplesLeft, ProbesLeft, Entry.FirstReason, LocalHazards, Phase == 1))
            {
                Score = ScoreDetonationMove(Entry.Soldier, Path, Score);
                bFound = SweepClaimCurrent(PlayerID, HistoryIndex)
                    && Score > 2.0 && CanUseMove(Entry.Soldier, Path);
                if (!bFound)
                    Reason = "sweep_retry_controller_rejected";
            }
            Planner.SweepOutcome = Reason;
            if (Phase == 0 && Planner.HasSweepSteps())
                ++StepsLeft;
            if (bFound || SharedRetryGoal.Length != 1)
                break;
        }
        if (bFound || SharedRetryGoal.Length != 1 || StepsLeft == 0)
            break;
    }
    TraceSweepTrials(Options, Trials, HistoryIndex);
    if (bFound)
    {
        SelectedSoldier = Entry.Soldier;
        SelectedMarker = Entry.MarkerGoal;
        return true;
    }
    if (SharedRetryGoal.Length == 1 && SweepClaimCurrent(PlayerID, HistoryIndex))
    {
        for (Index = 0; Index < Trials.Length; ++Index)
        {
            if (Trials[Index].HasUnsafeSweep())
                RiskActors.AddItem(Options[Index].Soldier.ObjectID);
        }
    }
    Path.Length = 0;
    Score = 0.0;
    Evidence = "";
    return false;
}

/** Keeping the current tile requires positive coverage from the same
 * delayed and ready-blast snapshots used by movement planning.
 */
private function bool SafeSweepOrigin(XComGameState_Unit Soldier, APX_ExplosiveCoverKnowledge Snapshot)
{
    local array<TTile> Bounds;
    local float Damage, Risk;
    local int Centers, Coverage;

    if (Soldier == none || DetonationHazards == none
        || !class'APX_MissionPlanner'.static.IsKnownCombatTile(Soldier.TileLocation)
        || class'APX_HazardKnowledge'.static.HasBlockingHazard(Soldier, Soldier.TileLocation)
        || !class'APX_ExplosiveCoverKnowledge'.static.ReadExitBounds(Soldier, Snapshot, Bounds)
        || class'APX_ExplosiveCoverKnowledge'.static.IsInReadyExplosionBounds(Soldier.TileLocation, Bounds))
        return false;
    Risk = DetonationHazards.ReadDelayedRisk(Soldier.TileLocation, Damage, Centers, Coverage);
    return Risk == 0.0 && Coverage > 0;
}

/** Review only the already selected low-score self order after the last
 * movement attempt. Never borrow another soldier's rejected approach.
 */
private function string SweepReserveReason(XComGameState_Unit Soldier, const out AvailableAction Order,
    int Slot, int PlayerID, int Turn, int HistoryIndex, XComGameState_BattleData Battle,
    APX_ExplosiveCoverKnowledge Snapshot, const out array<int> RiskActors)
{
    if (Soldier == none || RiskActors.Find(Soldier.ObjectID) == INDEX_NONE)
        return "unproven_route";
    if (!SweepClaimCurrent(PlayerID, HistoryIndex) || !CurrentFireDecision(HistoryIndex, PlayerID)
        || !class'APX_SquadPlanner'.static.IsLocalSoldier(Soldier, PlayerID)
        || `XCOMHISTORY.GetGameStateForObjectID(Soldier.ObjectID) != Soldier
        || Soldier.bRemoved || !Soldier.IsAbleToAct() || !class'APX_MissionPlanner'.static.HasSweepMovePoints(Soldier))
        return "changed";
    if (!class'APX_MissionPlanner'.static.HasSolePendingSweep(Battle)
        || class'APX_MissionPlanner'.static.HasActiveMissionDeadline()
        || class'APX_MissionPlanner'.static.HasBleedingSquadmate(Soldier)
        || class'APX_MissionPlanner'.static.ShouldEvacuate(Soldier)
        || PatrolAmbushPlanner == none || (PatrolAmbushPlanner.CurrentPhase() != 'none'
            && (PatrolAmbushPlanner.CurrentPhase() != 'abort' || PatrolAmbushPlanner.HasActiveStaging()
                || !class'APX_LastSoldier'.static.IsAlone(Soldier)))
        || PatrolAmbushPlanner.CanWaitForContact() || !bSquadOverwatchSafe)
        return "priority";
    if (SweepReserve == none || !SweepReserve.Available(PlayerID, Turn, Soldier.ObjectID, HistoryIndex, Battle))
        return "limit";
    if (!SafeSweepOrigin(Soldier, Snapshot))
        return "unsafe_origin";
    if (!CanUseAction(Soldier, Order, Slot) || !class'APX_PreContactPoison'.static.HasFundedSweepArm(Soldier, Order, Slot))
        return "unfunded";
    if (!CurrentFireDecision(HistoryIndex, PlayerID))
        return "changed";
    return "unsafe_route";
}

/** Find a native self reload and the same legal arm on the active primary.
 * An unverified cost, non-self payload or ambiguous duplicate is not an offer.
 */
private function bool ReadSearchOffers(XComGameState_Unit Soldier, XComGameState_Item Weapon,
    out SearchRefill Review, out XComGameState_Ability Arm)
{
    local GameRulesCache_Unit Cache;
    local AvailableAction Candidate;
    local XComGameState_Ability Ability, Refill;
    local int TargetIndex, Remaining;

    Review.Reason = "cache_unavailable";
    if (`TACTICALRULES == none || !`TACTICALRULES.GetGameRulesCache_Unit(Soldier.GetReference(), Cache)
        || Cache.AvailableActions.Length > 128)
        return false;
    Review.Reason = "missing_pair";
    foreach Cache.AvailableActions(Candidate)
    {
        if (!Candidate.bInputTriggered || Candidate.bFreeAim || Candidate.AvailableCode != 'AA_Success'
            || Candidate.AvailableTargets.Length > 1)
            continue;
        Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Candidate.AbilityObjectRef.ObjectID));
        if (Ability == none || Ability.OwnerStateObject.ObjectID != Soldier.ObjectID
            || Ability.SourceWeapon.ObjectID != Weapon.ObjectID || Ability.GetMyTemplate() == none
            || Ability.GetMyTemplate().AbilityMultiTargetStyle != none)
            continue;
        TargetIndex = class'APX_CombatPlanner'.static.FindSelfTarget(Candidate, Soldier.ObjectID);
        if ((Candidate.AvailableTargets.Length > 0 && (TargetIndex == INDEX_NONE
            || Candidate.AvailableTargets[TargetIndex].AdditionalTargets.Length > 0))
            || !CanUseAction(Soldier, Candidate, TargetIndex))
            continue;
        if (Ability.ObjectID == Review.ArmID
            && class'APX_CombatPlanner'.default.OverwatchAbilities.Find(Ability.GetMyTemplateName()) != INDEX_NONE
            && class'APX_RoutineOverwatchEvidence'.static.ArmFamily(Ability.GetMyTemplateName()) == 1)
            Arm = Ability;
        if (Ability.GetMyTemplateName() == 'Reload'
            && class'APX_CombatPlanner'.default.ReloadAbilities.Find(Ability.GetMyTemplateName()) != INDEX_NONE)
        {
            if (Refill != none)
            {
                Review.Reason = "ambiguous_reload";
                return false;
            }
            Refill = Ability;
            Review.ReloadAction = Candidate;
            Review.ReloadIndex = TargetIndex;
        }
    }
    if (Arm == none || Refill == none)
        return false;
    Review.Reason = "unknown_cost";
    Review.Cost = class'APX_CombatPlanner'.static.ReadReloadPointCost(Soldier, Refill, Weapon,
        Remaining, Review.StandardLeft);
    return Review.StandardLeft >= 0 && Remaining >= Review.StandardLeft
        && ((Review.Cost == 0 && Review.StandardLeft > 0) || Review.Cost == 1);
}

/** Price only a last round in a multi-round primary. The ordinary partial
 * reload scale is weighted by missing capacity. Pay the no-lane reserve
 * value when spending the last response, and the search exposure rate.
 * A verified free refill preserves the response. A paid one never displaces
 * an already winning search route or a plausible covered reaction lane.
 */
private static function float SearchRefillValue(int Ammo, int Capacity, int Cost, int StandardLeft,
    int Lane, float Exposure, bool bMoving)
{
    local float Value;

    if (Ammo != 1 || Capacity <= Ammo || Cost < 0 || Cost > 1 || StandardLeft < 0)
        return -1.0;
    if (Cost == 0 && StandardLeft > 0)
        return 21.0;
    if (Cost != 1 || bMoving || Lane != 0 || Exposure < 0.0)
        return -1.0;
    Value = class'APX_CombatPlanner'.static.ScorePartialReload(false, false)
        * float(Capacity - Ammo) / float(Capacity);
    if (StandardLeft == 0)
        Value -= 2.0;
    return FMax(0.0, Value - 0.12 * Exposure);
}

/** Estimate current geometry and the cost of waiting using the shared
 * decision budgets. An occluded sample is not a forecast of the AI's move.
 */
private function bool ReadSearchPosition(XComGameState_Unit Soldier, XComGameState_Ability Arm,
    int HistoryIndex, const out array<StateObjectReference> Contacts,
    out int RemainingPairs, out int RemainingLOS, out SearchRefill Review)
{
    local XComGameState_Ability Shot;
    local array<StateObjectReference> Enemies;

    Review.Reason = "unknown_lane";
    Shot = class'APX_CombatPlanner'.static.ResolveStockReactionShot(Soldier, Arm);
    if (Shot == none || Shot.SourceWeapon.ObjectID != Arm.SourceWeapon.ObjectID
        || Shot.GetMyTemplate() == none || Shot.GetMyTemplate().AbilityTargetStyle == none
        || Shot.GetMyTemplate().AbilityTargetStyle.Class != class'X2AbilityTarget_Single'
        || Contacts.Length == 0 || Contacts.Length > 64)
        return false;
    Enemies = Contacts;
    class'APX_MissionPlanner'.static.FilterLiveThreats(Soldier, Enemies);
    if (Enemies.Length == 0 || RemainingPairs < Enemies.Length || RemainingLOS < 2 * Enemies.Length)
        return false;
    Review.Lane = class'APX_ContactEnvelope'.static.RepeatLaneGroup(Soldier, Shot, Soldier.TileLocation,
        HistoryIndex, Enemies, RemainingPairs, RemainingLOS);
    if (Review.Lane < 0)
        return false;
    if (Review.Lane > 0)
    {
        Review.Lane = 1;
        Review.Reason = "covered_lane";
        return false;
    }
    Review.Reason = "unknown_exposure";
    if (RemainingLOS < Enemies.Length)
        return false;
    RemainingLOS -= Enemies.Length;
    Review.Exposure = class'APX_MissionPlanner'.static.ExposureRisk(Soldier, Soldier.TileLocation, Enemies);
    return Review.Exposure >= 0.0;
}

/** Reconsider only the final low-valued arm or a winning search route.
 * The reported evidence belongs to this actor, not the calm squad streak.
 * No AP or item state is spent here. A new decision follows any submission.
 */
private function bool CompareSearchRefill(XComGameState_Unit Soldier, AvailableAction Winner,
    bool bMoving, float WinningScore, int Turn, int HistoryIndex,
    const out array<StateObjectReference> Contacts, out int RemainingPairs,
    out int RemainingLOS, out SearchRefill Review)
{
    local XComGameState_Item Weapon;
    local XComGameState_Ability Arm;
    local int PlayerID;

    Review.Cost = -1;
    Review.StandardLeft = -1;
    Review.Lane = -1;
    Review.Exposure = -1.0;
    Review.Value = -1.0;
    Review.Ammo = -1;
    Review.Capacity = -1;
    PlayerID = Soldier.GetAssociatedPlayerID();
    Review.Prior = RoutineOverwatch.PriorArmResult(PlayerID, Turn, Soldier.ObjectID, HistoryIndex);
    Review.ArmID = RoutineOverwatch.PriorArmID(Soldier.ObjectID);
    Review.Reason = "prior_unconfirmed";
    if (Review.Prior == 2)
        Review.Reason = "previous_reaction";
    if (Review.Prior != 1)
        return false;
    Review.Reason = "other_order";
    if (!bMoving && Winner.AbilityObjectRef.ObjectID != Review.ArmID)
        return false;
    Review.Reason = "priority_or_contact";
    if (!IsCurrentAidDecision(HistoryIndex) || !Soldier.IsAbleToAct() || Soldier.IsConcealed()
        || HasAmbushStationaryHazard(Soldier) || DetonationDecisionHistory != INDEX_NONE
        || class'APX_MissionPlanner'.static.HasCombatThreats(Soldier)
        || class'APX_MissionPlanner'.static.HasActiveMissionDeadline()
        || class'APX_MissionPlanner'.static.HasBleedingSquadmate(Soldier)
        || class'APX_MissionPlanner'.static.ShouldEvacuate(Soldier))
        return false;
    Review.Reason = "not_last_round";
    Weapon = Soldier.GetItemInSlot(eInvSlot_PrimaryWeapon);
    if (Weapon == none || Weapon.bRemoved || Weapon.OwnerStateObject.ObjectID != Soldier.ObjectID
        || X2WeaponTemplate(Weapon.GetMyTemplate()) == none)
        return false;
    Review.Ammo = Weapon.Ammo;
    Review.Capacity = Weapon.GetClipSize();
    if (Review.Ammo != 1 || Review.Capacity <= 1 || !ReadSearchOffers(Soldier, Weapon, Review, Arm))
        return false;
    if (Review.Cost > 0)
    {
        Review.Reason = "search_progress";
        if (bMoving || !ReadSearchPosition(Soldier, Arm, HistoryIndex, Contacts,
            RemainingPairs, RemainingLOS, Review))
            return false;
    }
    Review.Value = SearchRefillValue(Review.Ammo, Review.Capacity, Review.Cost, Review.StandardLeft,
        Review.Lane, Review.Exposure, bMoving);
    Review.Reason = "incumbent";
    if (!(Review.Value > WinningScore))
        return false;
    Review.Reason = "recheck";
    if (!IsCurrentAidDecision(HistoryIndex) || !CanUseAction(Soldier, Review.ReloadAction, Review.ReloadIndex)
        || RoutineOverwatch.PriorArmResult(PlayerID, Turn, Soldier.ObjectID, HistoryIndex) != 1)
        return false;
    Review.Reason = "paid_refill";
    if (Review.Cost == 0)
        Review.Reason = "free_refill";
    return true;
}

/** Diagnostic values describe a comparison only. The ordinary chosen and
 * submission records establish the actual order and native return.
 */
private function string DescribeSearchRefill(XComGameState_Unit Soldier, int Turn,
    bool bMoving, float WinningScore, const out SearchRefill Review)
{
    return "unit=" $ Soldier.ObjectID @ "turn=" $ Turn @ "prior=" $ Review.Prior
        @ "arm=" $ Review.ArmID @ "ammo=" $ Review.Ammo @ "clip=" $ Review.Capacity
        @ "cost=" $ Review.Cost @ "standard_left=" $ Review.StandardLeft
        @ "lane=" $ Review.Lane @ "exposure=" $ Review.Exposure
        @ "search_move=" $ string(bMoving) @ "incumbent=" $ WinningScore
        @ "refill=" $ Review.Value @ "reason=" $ Review.Reason;
}

/** Compare only the final, low-value arm of a soldier who did not react last
 * turn. Keep native legality and current hazard observations across the probe.
 * Queue the optional comparison separately from the ultimately submitted order.
 */
private function bool CompareRepeatOverwatch(XComGameState_Unit Soldier, AvailableAction Action,
    int TargetIndex, int Turn, int HistoryIndex, bool bCombat,
    const out array<StateObjectReference> ContactUnits, const out array<StateObjectReference> ContactInteractives,
    APX_ExplosiveCoverKnowledge ExplosionSnapshot, out int RemainingDetectors, out int RemainingTiles,
    out int RemainingLOS, out int RemainingCover, out int RemainingConcealment,
    out array<TTile> Path, out string Evidence, const out SweepRecoveryOption Sweep,
    float ArmScore, out float ProgressGain, out int ComparedArmID)
{
    local XComGameState_Ability Arm;
    local APX_HazardKnowledge Hazards;
    local array<TTile> Blocked;
    local string Reason, LaneEvidence;
    local TTile SharedStop;
    local bool bBetter;

    ComparedArmID = 0;
    ProgressGain = 0.0;
    LaneEvidence = "origin_lane=-1 new_lane=-1";

    if (!RoutineOverwatch.HadSilentOrder(Soldier.GetAssociatedPlayerID(), Turn, Soldier.ObjectID, HistoryIndex)
        || !CanUseAction(Soldier, Action, TargetIndex))
        return false;
    Arm = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Action.AbilityObjectRef.ObjectID));
    if (Arm == none || class'APX_CombatPlanner'.default.OverwatchAbilities.Find(Arm.GetMyTemplateName()) == INDEX_NONE)
        return false;
    ComparedArmID = Action.AbilityObjectRef.ObjectID;
    Reason = "urgent_order_retained";
    if (!class'APX_MissionPlanner'.static.HasActiveMissionDeadline()
        && !class'APX_MissionPlanner'.static.HasBleedingSquadmate(Soldier)
        && !class'APX_MissionPlanner'.static.ShouldEvacuate(Soldier)
        && !HasAmbushStationaryHazard(Soldier)
        && (DetonationDecisionHistory == INDEX_NONE || IsCurrentDetonationDecision(HistoryIndex)))
    {
        if (DetonationDecisionHistory != INDEX_NONE)
            Hazards = DetonationHazards;
        CollectRoutineBlockedEndpoints(Soldier.ObjectID, Blocked);
        bBetter = class'APX_MissionPlanner'.static.ChooseRepeatOverwatchMove(Soldier, Arm,
            HistoryIndex, bCombat, Blocked, ContactUnits, ContactInteractives, ExplosionSnapshot,
            Hazards, RemainingDetectors, RemainingTiles, RemainingLOS, RemainingCover,
            RemainingConcealment, Path, Evidence, Reason, Sweep.Soldier == Soldier,
            Sweep.FailedGoal, Sweep.MarkerGoal, RouteTempo, Turn, ArmScore, ProgressGain, LaneEvidence);
        // Re-evaluate the idle pair even if no replacement path survived the
        // normal hazard gates. Never turn a hypothesis into an attack target.
        if (!bCombat)
        {
            SharedStop = Soldier.TileLocation;
            if (bBetter && Path.Length > 1)
                SharedStop = Path[Path.Length - 1];
            if (class'APX_ContactEnvelope'.static.CompareSharedApproach(Soldier,
                class'APX_CombatPlanner'.static.ResolveStockReactionShot(Soldier, Arm),
                SharedStop, HistoryIndex, ContactUnits, RemainingDetectors, RemainingLOS, LaneEvidence) < 0)
            {
                bBetter = false;
                ProgressGain = 0.0;
                Reason = "isolated_approach";
            }
        }
        if (bBetter && (!CanUseMove(Soldier, Path) || !class'APX_MissionPlanner'.static.HasLegalMove(Soldier)
            || !RoutineOverwatch.HadSilentOrder(Soldier.GetAssociatedPlayerID(), Turn, Soldier.ObjectID, HistoryIndex)))
        {
            bBetter = false;
            ProgressGain = 0.0;
            Reason = "move_revalidation_failed";
        }
    }
    if (MissionRecorder != none)
    {
        if (bBetter)
            LaneEvidence = LaneEvidence @ "destination=" $ Path[Path.Length - 1].X $ ","
                $ Path[Path.Length - 1].Y $ "," $ Path[Path.Length - 1].Z;
        MissionRecorder.QueueRoutineOverwatchMarker("repeat_overwatch",
            "unit=" $ Soldier.ObjectID @ "turn=" $ Turn @ "prior_turn=" $ (Turn - 1)
            @ "ap=" $ Soldier.NumActionPoints('standard') @ "move_preferred=" $ string(bBetter)
            @ "reason=" $ Reason @ "los_left=" $ RemainingLOS @ "pairs_left=" $ RemainingDetectors
            @ "history=" $ HistoryIndex @ "owner=" $ Soldier.GetAssociatedPlayerID()
            @ "arm=" $ ComparedArmID @ "arm_score=" $ ArmScore @ LaneEvidence);
    }
    return bBetter;
}

/** Compare a native Overwatch order with the one already qualified route.
 * The existing action economy must confirm the same arm cost after blue.
 * A hazardous starting tile preserves the ordinary escape decision.
 * Other existing danger, unavailable geometry and stale state also leave
 * the ordinary ranking in effect.
 */
function int EvaluateRoutineOverwatchPosition(XComGameState_Unit Soldier,
    const out RoutineOverwatchPosition Candidate, int HistoryIndex, int VerifiedPatrolGroupID,
    const out array<StateObjectReference> ContactUnits, out int RemainingDetectors, out int RemainingLOS,
    out string Evidence)
{
    local XComGameState_Ability ArmAbility, Shot;
    local XGUnit Visualizer;
    local array<name> PointsAfterMove;
    local float StartRisk, EndRisk;

    Evidence = "native_order_unavailable";
    if (Soldier == none || Candidate.UnitID != Soldier.ObjectID
        || Candidate.Path.Length < 2 || Candidate.Path[0] != Soldier.TileLocation
        || !CanUseMove(Soldier, Candidate.Path) || !CanUseAction(Soldier, Candidate.ArmAction, Candidate.TargetIndex))
        return 0;
    if (class'APX_HazardKnowledge'.static.HasBlockingHazard(Soldier, Soldier.TileLocation))
    {
        Evidence = "origin_hazard";
        return 0;
    }
    Visualizer = XGUnit(Soldier.GetVisualizer());
    if (Visualizer == none || Visualizer.m_kReachableTilesCache == none
        || class'APX_MissionPlanner'.static.ReadDetonationPathAP(
            Visualizer.m_kReachableTilesCache, Candidate.Path, Visualizer.GetMobility(), 1) != 1)
    {
        Evidence = "native_blue_cost_unavailable";
        return 0;
    }
    if (class'APX_MissionPlanner'.static.HasActiveMissionDeadline()
        || class'APX_MissionPlanner'.static.HasBleedingSquadmate(Soldier)
        || class'APX_MissionPlanner'.static.ShouldEvacuate(Soldier)
        || (ReadDetonationMoveIncrease(Soldier, Candidate.Path, StartRisk, EndRisk) >= 0.0
            && (StartRisk > 0.0 || EndRisk > 0.0)))
    {
        Evidence = "urgent_order_retained";
        return 0;
    }
    ArmAbility = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(
        Candidate.ArmAction.AbilityObjectRef.ObjectID));
    Shot = class'APX_CombatPlanner'.static.ResolveStockReactionShot(Soldier, ArmAbility);
    if (Shot == none || Shot.GetMyTemplate() == none || Shot.GetMyTemplate().AbilityTargetStyle == none
        || Shot.GetMyTemplate().AbilityTargetStyle.Class != class'X2AbilityTarget_Single')
    {
        Evidence = "reaction_template_unknown";
        return 0;
    }
    if (!class'APX_MissionPlanner'.static.ActionPointsAfterBlueMove(Soldier, PointsAfterMove)
        || !class'APX_MissionPlanner'.static.CanAttackWithActionPoints(ArmAbility, Soldier, PointsAfterMove))
    {
        Evidence = "reaction_ap_after_move_unavailable";
        return 0;
    }
    return class'APX_ContactEnvelope'.static.CompareRoutineReactionPositions(Soldier, Shot,
        Candidate.Path[Candidate.Path.Length - 1], HistoryIndex, VerifiedPatrolGroupID,
        ContactUnits, RemainingDetectors, RemainingLOS, Evidence);
}

/** Read one currently legal self-heal from this soldier's native action cache.
 * Only stock heal names with a recognized HP effect participate. Keep actual
 * action/target indices and project AP from native cost declarations; neither
 * after-heal blue nor after-blue heal is a promise of future target legality.
 * Bounded scan: 80 actions / 128 heal targets, never spend charges or AP here.
 */
private function bool FindCivilianSelfHeal(XComGameState_Unit Soldier,
    out AvailableAction HealAction, out int HealTarget, out float HealHP,
    out int HealRetainsBlue, out int MoveRetainsHeal)
{
    local GameRulesCache_Unit Cache;
    local AvailableAction Candidate;
    local XComGameState_Ability Heal, Move;
    local array<name> AfterMove, AfterHeal;
    local int Actions, Targets, Index, Blue, Retained;
    local float HP;
    local name AbilityName;

    HealTarget = INDEX_NONE;
    HealHP = 0.0;
    HealRetainsBlue = 0;
    MoveRetainsHeal = 0;
    if (Soldier == none || !Soldier.IsAbleToAct() || !Soldier.IsAlive()
        || Soldier.IsBleedingOut() || Soldier.bRemoved || Soldier.bRemovedFromPlay
        || Soldier.GetCurrentStat(eStat_HP) >= Soldier.GetMaxStat(eStat_HP)
        || `TACTICALRULES == none || `XCOMHISTORY == none
        || !class'APX_MissionPlanner'.static.ActionPointsAfterBlueMove(Soldier, AfterMove)
        || !`TACTICALRULES.GetGameRulesCache_Unit(Soldier.GetReference(), Cache))
        return false;
    Move = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Soldier.FindAbility('StandardMove').ObjectID));
    if (Move == none)
        return false;
    foreach Cache.AvailableActions(Candidate)
    {
        if (++Actions > 80)
            return false;
        if (Candidate.AvailableCode != 'AA_Success' || !Candidate.bInputTriggered || Candidate.bFreeAim)
            continue;
        Heal = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Candidate.AbilityObjectRef.ObjectID));
        if (Heal == none || Heal.OwnerStateObject.ObjectID != Soldier.ObjectID)
            continue;
        AbilityName = Heal.GetMyTemplateName();
        if ((AbilityName != 'MedikitHeal' && AbilityName != 'NanoMedikitHeal' && AbilityName != 'GremlinHeal')
            || class'APX_CombatPlanner'.default.HealAbilities.Find(AbilityName) == INDEX_NONE)
            continue;
        HP = class'APX_MissionPlanner'.static.CivilianSelfHealHP(Soldier, Heal);
        if (HP <= 0.0 || !class'APX_ActionEconomy'.static.ProjectAfterAction(Heal, Soldier, AfterHeal))
            continue;
        Blue = 0;
        Retained = 0;
        if (class'APX_MissionPlanner'.static.CanAttackWithActionPoints(Move, Soldier, AfterHeal))
            Blue = 1;
        if (class'APX_MissionPlanner'.static.CanAttackWithActionPoints(Heal, Soldier, AfterMove))
            Retained = 1;
        for (Index = 0; Index < Candidate.AvailableTargets.Length; ++Index)
        {
            if (++Targets > 128)
                return false;
            if (Candidate.AvailableTargets[Index].PrimaryTarget.ObjectID != Soldier.ObjectID
                || Candidate.AvailableTargets[Index].AdditionalTargets.Length != 0
                || !CanUseAction(Soldier, Candidate, Index))
                continue;
            if (HealTarget == INDEX_NONE || HP > HealHP || (HP == HealHP && Blue > HealRetainsBlue))
            {
                HealAction = Candidate;
                HealTarget = Index;
                HealHP = HP;
                HealRetainsBlue = Blue;
                MoveRetainsHeal = Retained;
            }
        }
    }
    return HealTarget != INDEX_NONE;
}

/** Inspect only the already competing legal, stationary single-target attack.
 * Use the existing native damage/armour preview, not a new target or aim query
 * against hidden units. Limit credit by full-hit chance (grazes are not kills).
 * Zero target/chance means no qualifying alternative; normal ranking remains.
 */
private function float CivilianAttackOpportunity(XComGameState_Unit Soldier,
    AvailableAction Action, int TargetIndex, out int AttackTargetID)
{
    local XComGameState_Ability Ability;
    local XComGameState_Unit Enemy;
    local X2AbilityTemplate Template;
    local AvailableTarget Target;
    local array<StateObjectReference> Enemies;
    local ShotBreakdown Breakdown;
    local float KillChance;
    local int HitChance, FullHitChance;

    AttackTargetID = 0;
    if (Soldier == none || TargetIndex < 0 || TargetIndex >= Action.AvailableTargets.Length
        || !Action.bInputTriggered || Action.bFreeAim || !CanUseAction(Soldier, Action, TargetIndex))
        return 0.0;
    Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Action.AbilityObjectRef.ObjectID));
    if (Ability == none || class'APX_CombatPlanner'.default.AttackAbilities.Find(Ability.GetMyTemplateName()) == INDEX_NONE)
        return 0.0;
    Template = Ability.GetMyTemplate();
    if (Template == none || Template.AbilityToHitCalc == none || Template.AbilityTargetStyle == none
        || Template.AbilityTargetStyle.Class != class'X2AbilityTarget_Single'
        || Template.AbilityToHitCalc.IsA('X2AbilityToHitCalc_StandardMelee')
        || Template.AbilityMultiTargetStyle != none
        || (Template.TargetingMethod != none && Template.TargetingMethod.default.ProvidesPath))
        return 0.0;
    Target = Action.AvailableTargets[TargetIndex];
    Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Target.PrimaryTarget.ObjectID));
    class'APX_MissionPlanner'.static.GetImmediateThreats(Soldier, Enemies);
    if (Target.AdditionalTargets.Length != 0 || Enemies.Length > 16
        || !class'APX_CombatPlanner'.static.IsVisibleHostile(Soldier, Enemy, Enemies))
        return 0.0;
    if (class'APX_CombatPlanner'.static.ScoreAttack(Ability, Target, Enemy, false, -1, false, false, KillChance) <= 0.0)
        return 0.0;
    HitChance = Clamp(Ability.GetShotBreakdown(Target, Breakdown), 0, 100);
    if (HitChance <= 0)
        return 0.0;
    FullHitChance = Clamp(Breakdown.ResultTable[eHit_Success] + Breakdown.ResultTable[eHit_Crit], 0, HitChance);
    AttackTargetID = Enemy.ObjectID;
    return KillChance * float(FullHitChance) / float(HitChance);
}

/** Compare this soldier's verified self-heal, legal rescue path and the
 * already selected legal attack (if any). One shared decision budget, no
 * second path search or action execution. 0 normal ranking, 1 heal, 2 attack.
 * Unknown/stale data always leaves the existing ranking unchanged.
 */
private function int CompareCivilianSelfHeal(XComGameState_Unit Soldier,
    const out array<TTile> Path, int CivilianID, int Margin, int HistoryIndex, float RescueScore,
    bool bCompetingAttack, AvailableAction CompetingAction, int CompetingTarget,
    out int RemainingComparisons, out int RemainingChecks,
    out AvailableAction HealAction, out int HealTarget, out float HealScore, out string Evidence)
{
    local XComGameState_Unit Civilian;
    local array<StateObjectReference> Enemies;
    local float HP, HealHP, StartDamage, EndDamage, RemovedDamage, KillChance;
    local int HealRetainsBlue, MoveRetainsHeal, AttackID, Threats, RemovedThreats, Choice;
    local bool bInRing;
    local TTile Destination;

    HealScore = -10000.0;
    HealTarget = INDEX_NONE;
    Evidence = "medical_choice=not_applicable";
    if (Soldier == none || Margin < 0 || Path.Length < 2 || Path[0] != Soldier.TileLocation
        || `XCOMHISTORY == none || `XCOMHISTORY.GetCurrentHistoryIndex() != HistoryIndex
        || Soldier.GetCurrentStat(eStat_HP) >= Soldier.GetMaxStat(eStat_HP))
        return 0;
    Evidence = "medical_choice=budget";
    if (RemainingComparisons <= 0 || RemainingChecks < 3)
        return 0;
    --RemainingComparisons;
    // Do not increase the priority of a stationary action on a known hazard.
    Evidence = "medical_choice=stationary_hazard";
    if (HasAmbushStationaryHazard(Soldier))
        return 0;
    Evidence = "medical_choice=no_native_self_heal";
    if (!FindCivilianSelfHeal(Soldier, HealAction, HealTarget, HealHP, HealRetainsBlue, MoveRetainsHeal))
        return 0;
    Evidence = "medical_choice=risk_unknown";
    Civilian = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(CivilianID));
    if (!class'APX_CivilianRescueKnowledge'.static.IsVisibleRescueCivilian(Civilian))
        return 0;
    if (bCompetingAttack)
        KillChance = CivilianAttackOpportunity(Soldier, CompetingAction, CompetingTarget, AttackID);
    Destination = Path[Path.Length - 1];
    if (!class'APX_MissionPlanner'.static.ReadCivilianMedicalRisk(Soldier, Civilian, Destination,
        HistoryIndex, AttackID, RemainingChecks, Enemies, StartDamage, EndDamage, RemovedDamage, Threats, RemovedThreats))
        return 0;
    // Alien Ruler reactions can occur before any subsequent own action; no
    // AP-only projection can promise a two-action sequence in this case.
    if (class'APX_ActionEconomy'.static.HasVisibleRulerReaction(Soldier, Enemies))
    {
        HealRetainsBlue = 0;
        MoveRetainsHeal = 0;
    }
    if (`XCOMHISTORY.GetCurrentHistoryIndex() != HistoryIndex)
        return 0;
    bInRing = Destination.Z == Civilian.TileLocation.Z
        && class'APX_MissionPlanner'.static.TileDistance(Destination, Civilian.TileLocation)
            <= Civilian.RescueRingRadius / class'XComWorldData'.const.WORLD_StepSize;
    HP = Soldier.GetCurrentStat(eStat_HP) + Soldier.GetCurrentStat(eStat_ShieldHP);
    Choice = class'APX_MissionPlanner'.static.CivilianMedicalPreference(Margin, bInRing, Threats,
        HP, HealHP, StartDamage, EndDamage, HealRetainsBlue > 0, MoveRetainsHeal > 0,
        KillChance, RemovedDamage, RemovedThreats);
    if (Choice == 1)
        HealScore = class'APX_MissionPlanner'.static.CivilianMedicalCompetitionScore(
            class'APX_CombatPlanner'.static.ScoreMedical(Soldier, Soldier, false), RescueScore);
    Evidence = "medical_choice=" $ Choice @ "medical_unit=" $ Soldier.ObjectID
        @ "medical_civilian=" $ CivilianID @ "medical_health_shield=" $ HP @ "medical_heal_hp=" $ HealHP
        @ "medical_nominal_origin=" $ StartDamage @ "medical_nominal_endpoint=" $ EndDamage
        @ "medical_in_ring=" $ string(bInRing) @ "medical_civilian_threats=" $ Threats
        @ "medical_blue_after_heal=" $ HealRetainsBlue @ "medical_heal_after_blue=" $ MoveRetainsHeal
        @ "medical_attack_target=" $ AttackID @ "medical_kill_estimate=" $ KillChance
        @ "medical_heal_score=" $ HealScore;
    return Choice;
}

/** Apply the same shot and self-heal comparison to either kind of approach.
 * Return 0 to keep the plan, 1 for a move or 2 for a legal heal. The caller
 * owns the path and rechecks the frame before using either result.
 */
private function int PreferCivilianOffer(XComGameState_Unit Soldier, const out array<TTile> Path,
    int CivilianID, int Margin, int HistoryIndex, float Score, bool bCompetingAttack,
    out int Comparisons, out int Checks, out string MedicalEvidence,
    out AvailableAction BestAction, out int BestTargetIndex, out float BestScore)
{
    local AvailableAction HealAction;
    local int Choice, HealTarget;
    local float HealScore;

    if (!TraceCandidateMove(Soldier, Path, Score) || Score <= BestScore)
        return 0;
    Choice = CompareCivilianSelfHeal(Soldier, Path, CivilianID, Margin, HistoryIndex, Score,
        bCompetingAttack, BestAction, BestTargetIndex, Comparisons, Checks,
        HealAction, HealTarget, HealScore, MedicalEvidence);
    if (`XCOMHISTORY.GetCurrentHistoryIndex() != HistoryIndex || Choice == 2)
        return 0;
    if (Choice == 1 && HealScore > BestScore && CanUseAction(Soldier, HealAction, HealTarget)
        && TraceCandidateAction(Soldier, "civilian_self_heal", HealAction, HealTarget, HealScore))
    {
        BestAction = HealAction;
        BestTargetIndex = HealTarget;
        BestScore = HealScore;
        return 2;
    }
    BestScore = Score;
    return 1;
}

/** Estimate a one-turn loss budget from successive starts of local turns.
 * A rescue transfers one marker without changing margin. A rewind, player
 * change or discontinuity invalidates the sample. No future order is assumed.
 */
private function int ObserveRescuePace(int PlayerID, int LocalTurn, int Margin, int FrameIndex)
{
    local XComGameStateHistory History;
    local bool bContinuous;

    History = `XCOMHISTORY;
    bContinuous = History != none && History == RescueHistory && RescueAnchor != none
        && RescuePlayer == PlayerID && FrameIndex >= RescueIndex && LocalTurn >= RescueTurn
        && History.GetGameStateFromHistory(RescueIndex) == RescueAnchor;
    if (bContinuous && LocalTurn == RescueTurn)
        return RescueLossRate;
    RescueLossRate = 1;
    if (bContinuous && LocalTurn == RescueTurn + 1)
        RescueLossRate = Clamp(RescueMarginAtStart - Margin, 0, 4);
    RescueHistory = History;
    RescueIndex = FrameIndex;
    RescueAnchor = History.GetGameStateFromHistory(FrameIndex);
    RescueTurn = LocalTurn;
    RescuePlayer = PlayerID;
    RescueMarginAtStart = Margin;
    return RescueLossRate;
}

/** Keep the extra pass independent of history enumeration at zero margin.
 * Rank at most six actors by distance in tiles to the nearest observed
 * marker, breaking ties by actor ID. No reachability is inferred here.
 */
private static function QueueCivilianRetry(out array<CivilianRetryOption> Options,
    CivilianRetryOption Entry, int Margin, const out array<TTile> Markers)
{
    local int Index;
    local TTile Tile;

    Entry.Distance = 1000000.0;
    foreach Markers(Tile)
    {
        Entry.Distance = FMin(Entry.Distance, class'APX_MissionPlanner'.static.TileDistance(
            Entry.Soldier.TileLocation, Tile));
    }
    for (Index = 0; Index < Options.Length; ++Index)
    {
        if (Entry.Distance < Options[Index].Distance || (Entry.Distance == Options[Index].Distance
            && Entry.Soldier.ObjectID < Options[Index].Soldier.ObjectID))
            break;
    }
    Options.InsertItem(Index, Entry);
}

/** Once the squad has completed its ordinary offers, compare at most four
 * unused probes, one per soldier. Record the frame only after spending a
 * probe. No route survives this decision and no order is submitted here.
 * Reason describes the leading verified path or the last rejection.
 */
private function bool FindCivilianAlternative(const out array<CivilianRetryOption> Options,
    const out array<StateObjectReference> Civilians, int Margin, int HistoryIndex, int PlayerID,
    out int Probes, out int Concealment, out int CoverChecks, out XComGameState_Unit Rescuer,
    out array<TTile> Path, out float Score, out int CivilianID, out string Reason,
    APX_ExplosiveCoverKnowledge ExplosionSnapshot, APX_CivilianDelay CivilianDelay)
{
    local CivilianRetryOption Entry;
    local XComGameStateHistory ProbeHistory;
    local XComGameState ProbeFrame;
    local array<TTile> Proposal;
    local string Outcome;
    local int TargetID, InitialProbes, BeforeAttempt;
    local float Value;
    local bool bFound;

    Rescuer = none;
    Path.Length = 0;
    Score = 0.0;
    CivilianID = 0;
    InitialProbes = Probes;
    ProbeHistory = DetonationCaptureHistory;
    ProbeFrame = DetonationCaptureFrame;
    Reason = "unchanged_frame";
    if (CivilianProbeHistory == DetonationCaptureHistory && CivilianProbeFrame == DetonationCaptureFrame
        && CivilianProbeIndex == HistoryIndex && CivilianProbePlayerID == PlayerID)
        return false;
    if (Margin <= 1 && (Civilians.Length == 0 || CoverChecks <= 0))
    {
        Reason = "no_markers";
        if (Civilians.Length > 0)
            Reason = "cover_budget";
        return false;
    }
    Reason = "no_eligible_soldier";
    foreach Options(Entry)
    {
        if (InitialProbes - Probes >= 4 || !IsCurrentAidDecision(HistoryIndex))
            break;
        if (Margin <= 1 && (!CurrentFireDecision(HistoryIndex, PlayerID)
            || !class'APX_SquadPlanner'.static.IsLocalSoldier(Entry.Soldier, PlayerID)))
        {
            Reason = "changed";
            return false;
        }
        if (Probes <= 0 || CoverChecks <= 0)
        {
            // Exhaustion on the next actor must not erase the actual
            // reason the last funded route failed (for example exposure).
            if (Rescuer == none && InitialProbes == Probes)
            {
                Reason = "budget";
                if (Margin <= 1 && CoverChecks <= 0)
                    Reason = "cover_budget";
            }
            break;
        }
        BeforeAttempt = Probes;
        bFound = class'APX_MissionPlanner'.static.ChooseCivilianAlternative(Entry.Soldier,
            Civilians, Entry.Tried, Margin, HistoryIndex, Probes, Concealment, CoverChecks,
            Proposal, Value, TargetID, Outcome, DetonationHazards, ExplosionSnapshot, CivilianDelay);
        // Account for work already done even if pause or OFF interrupts
        // the native call. Never mark the newer frame as already searched.
        if (BeforeAttempt == InitialProbes && Probes < BeforeAttempt)
        {
            CivilianProbeHistory = ProbeHistory;
            CivilianProbeFrame = ProbeFrame;
            CivilianProbeIndex = HistoryIndex;
            CivilianProbePlayerID = PlayerID;
        }
        if (!IsCurrentAidDecision(HistoryIndex) || (Margin == 0 && !CurrentFireDecision(HistoryIndex, PlayerID)))
            return false;
        if (bFound && !CanUseMove(Entry.Soldier, Proposal))
        {
            Outcome = "visited";
            bFound = false;
        }
        if (bFound)
            Value = ScoreDetonationMove(Entry.Soldier, Proposal, Value, Outcome == "ring");
        if (bFound && Value > Score)
        {
            Rescuer = Entry.Soldier;
            Path = Proposal;
            Score = Value;
            CivilianID = TargetID;
            Reason = Outcome;
        }
        else if (Rescuer == none && (InitialProbes == Probes || BeforeAttempt > Probes)
            && (Outcome != "no_new_endpoint" || Reason != "exposure"))
            Reason = Outcome;
    }
    if (Rescuer == none)
        return false;
    if (!IsCurrentAidDecision(HistoryIndex) || !Rescuer.IsAbleToAct()
        || !class'APX_MissionPlanner'.static.HasLegalMove(Rescuer))
    {
        Reason = "changed";
        return false;
    }
    return true;
}

/** The visible-contact snapshot exists even when no delayed field was present. */
function bool IsCurrentAidDecision(int HistoryIndex)
{
    return bEnabled && DetonationCaptureHistory != none && `XCOMHISTORY == DetonationCaptureHistory
        && DetonationCaptureFrame != none && DetonationCaptureHistory.GetCurrentHistoryIndex() == HistoryIndex
        && DetonationCaptureHistory.GetGameStateFromHistory(HistoryIndex) == DetonationCaptureFrame;
}

/** Recheck the winning cast, target and native route against this decision.
 * Update only a verified replacement. True means a move took the cast's place.
 */
function bool ApplyAidTiming(APX_AidTiming Timing, int HistoryIndex,
    const out array<StateObjectReference> VisibleEnemies, out XComGameState_Unit BestUnit,
    AvailableAction BestAction, out int BestTargetIndex, out float BestScore,
    out array<TTile> BestPath, out string BestMissionContactEvidence)
{
    local XComGameState_Unit Mover, Alternative;
    local XComGameState_Ability Ability;
    local array<TTile> ProposedPath;
    local string ProposedEvidence;
    local float ProposedScore;
    local int Choice;
    local string Detail;

    Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(BestAction.AbilityObjectRef.ObjectID));
    if (Ability == none || Ability.GetMyTemplateName() != 'AidProtocol'
        || BestTargetIndex < 0 || !CanUseAction(BestUnit, BestAction, BestTargetIndex)
        || !IsCurrentAidDecision(HistoryIndex) || HasAmbushStationaryHazard(BestUnit))
        return false;
    Mover = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(
        BestAction.AvailableTargets[BestTargetIndex].PrimaryTarget.ObjectID));
    if (Mover == none || Mover.GetAssociatedPlayerID() != BestUnit.GetAssociatedPlayerID()
        || HasAmbushStationaryHazard(Mover))
        return false;
    Timing.Driver = self;
    Timing.Caster = BestUnit;
    Timing.CastID = BestAction.AbilityObjectRef.ObjectID;
    Timing.CastSlot = BestTargetIndex;
    Choice = Timing.Compare(BestUnit, Mover, Ability, BestAction, BestTargetIndex, BestScore,
        HistoryIndex, VisibleEnemies, ProposedPath, ProposedScore, ProposedEvidence);
    if (Timing.Reason == "")
        return false;
    // Resolve the proposed recipient again before changing a native index.
    if (Choice == 2 && CanUseAction(BestUnit, BestAction, Timing.OtherIndex))
        Alternative = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(
            BestAction.AvailableTargets[Timing.OtherIndex].PrimaryTarget.ObjectID));
    if ((Choice == 1 && !CanUseMove(Mover, ProposedPath))
        || (Choice == 2 && (Alternative == none || Alternative.ObjectID != Timing.OtherID
            || Alternative.GetAssociatedPlayerID() != BestUnit.GetAssociatedPlayerID()
            || HasAmbushStationaryHazard(Alternative)))
        || !IsCurrentAidDecision(HistoryIndex))
    {
        Timing.Reason = "recheck_failed";
        Choice = 0;
    }
    if (MissionRecorder != none)
    {
        Detail = Timing.Describe(BestUnit.ObjectID, Mover.ObjectID, Choice)
            @ "timing_history=" $ HistoryIndex @ "timing_cast=" $ Timing.CastID;
        MissionRecorder.QueueRoutineOverwatchMarker("aid_timing", Detail);
    }
    if (Choice == 2)
    {
        BestTargetIndex = Timing.OtherIndex;
        BestScore = ProposedScore;
    }
    if (Choice != 1)
        return false;
    Timing.TravelerID = Mover.ObjectID;
    BestUnit = Mover;
    BestPath = ProposedPath;
    BestScore = ProposedScore;
    BestMissionContactEvidence = ProposedEvidence;
    return true;
}

/** Resolve only the final winner's own pair. A priority veto, rejected
 * endpoint or changing frame cannot authorize a replacement. A return of
 * one selects the native reload, two selects the existing blue path.
 */
function int CompareBindReload(APX_BindReload Option, XComGameState_Unit Soldier, int HistoryIndex,
    const out array<StateObjectReference> VisibleEnemies, bool bUrgent)
{
    local int Rebuilds, Choice;

    if (!IsCurrentAidDecision(HistoryIndex) || `XWORLD == none || Soldier == none
        || Soldier.ObjectID != Option.UnitID)
        return 0;
    Rebuilds = `XWORLD.NumRebuilds;
    Option.Reason = "priority";
    if (!bUrgent && DetonationDecisionHistory == INDEX_NONE && !HasAmbushStationaryHazard(Soldier)
        && !class'APX_MissionPlanner'.static.HasActiveMissionDeadline()
        && !class'APX_MissionPlanner'.static.ShouldEvacuate(Soldier)
        && !class'APX_MissionPlanner'.static.HasBleedingSquadmate(Soldier))
    {
        Option.Reason = "route_unavailable";
        if (Option.Path.Length > 1 && CanUseMove(Soldier, Option.Path)
            && CanUseAction(Soldier, Option.ReloadAction, Option.ReloadIndex))
            Choice = Option.Evaluate(Soldier, VisibleEnemies);
    }
    if (Choice != 0 && (!IsCurrentAidDecision(HistoryIndex) || `XWORLD == none
        || `XWORLD.NumRebuilds != Rebuilds || !CanUseMove(Soldier, Option.Path)
        || !CanUseAction(Soldier, Option.ReloadAction, Option.ReloadIndex)))
    {
        Option.Reason = "recheck_failed";
        Choice = 0;
    }
    if (MissionRecorder != none)
        MissionRecorder.QueueRoutineOverwatchMarker("bind_reload", Option.Describe(Choice));
    return Choice;
}

/** Recheck the retained route or standing shot against the original native
 * action. Return true only for movement. Discard stale comparisons.
 */
function bool ChooseLastSoldierMove(APX_LastSoldier Option, XComGameState_Unit Soldier,
    AvailableAction Action, int TargetIndex, float ShotScore, int HistoryIndex,
    const out array<StateObjectReference> VisibleEnemies, bool bUrgent)
{
    local bool bPreferMove, bCheckReload, bInvalidShot, bLostStrike;
    local int Rebuilds;
    local XComWorldData World;

    if (Soldier == none || Option.UnitID != Soldier.ObjectID || !IsCurrentAidDecision(HistoryIndex)
        || TargetIndex < 0 || TargetIndex >= Action.AvailableTargets.Length
        || Action.AvailableTargets[TargetIndex].PrimaryTarget.ObjectID != Option.TargetID
        || `XWORLD == none || !CanUseAction(Soldier, Action, TargetIndex))
        return false;
    World = `XWORLD;
    Rebuilds = World.NumRebuilds;
    bPreferMove = Option.PreferMove(Soldier, Action, TargetIndex, HistoryIndex, VisibleEnemies,
        bUrgent || DetonationDecisionHistory != INDEX_NONE || HasAmbushStationaryHazard(Soldier));
    // A stationary replacement needs its own native action check, never a move.
    bLostStrike = Option.bStandingChosen && (!IsCurrentAidDecision(HistoryIndex)
        || World != `XWORLD || World.NumRebuilds != Rebuilds
        || !CanUseAction(Soldier, Action, TargetIndex));
    bInvalidShot = Option.bStandingChosen && !bLostStrike
        && !CanUseAction(Soldier, Option.StandingAction, Option.StandingShotIndex);
    Option.bStaleMelee = Option.bMelee && (bLostStrike || World != `XWORLD || World.NumRebuilds != Rebuilds
        || !IsCurrentAidDecision(HistoryIndex));
    // A standalone escape can win with a loaded weapon and no reload offer.
    bCheckReload = Option.bReloadFirst
        || (Option.bMelee && bPreferMove && !Option.bMoveWon && Option.bMoveThenReload);
    if (bInvalidShot || Option.bStaleMelee || ((bPreferMove || Option.bRestoreShot || Option.bReloadFirst)
        && (!IsCurrentAidDecision(HistoryIndex) || `XWORLD == none
        || `XWORLD.NumRebuilds != Rebuilds || !CanUseMove(Soldier, Option.Path)
        || !CanUseAction(Soldier, Action, TargetIndex)
        || (bCheckReload && !CanUseAction(Soldier, Option.ReloadAction, Option.ReloadIndex)))))
    {
        Option.Reason = "recheck_failed";
        Option.bStandingChosen = false;
        Option.bRestoreShot = false;
        Option.bReloadFirst = false;
        bPreferMove = false;
    }
    if (MissionRecorder != none)
    {
        MissionRecorder.QueueRoutineOverwatchMarker("last_soldier", Option.Describe(ShotScore, bPreferMove));
        // Preserve the original row and use the same deferred decision for the ranges.
        if (Option.bMelee && Option.ReplyForecast != none && !Option.bStaleMelee && Option.Reason != "recheck_failed")
            MissionRecorder.QueueRoutineOverwatchMarker("last_soldier_melee", Option.ReplyForecast.Describe());
    }
    return bPreferMove;
}

/** Limit reordering to ordinary competition between attacks and defensive
 * waits. Keep rescue, support, evacuation and objective actions in place.
 */
private function string AreaDeferralGate(XComGameState_Unit Soldier, AvailableAction Action,
    int TargetIndex, int HistoryIndex)
{
    local XComGameState_Ability Ability;
    local name AbilityName;

    if (!IsCurrentAidDecision(HistoryIndex))
        return "stale_frame";
    if (DetonationDecisionHistory != INDEX_NONE)
        return "delayed";
    if (!CanUseAction(Soldier, Action, TargetIndex) || Soldier.IsConcealed())
        return "action_unavailable";
    if (HasAmbushStationaryHazard(Soldier))
        return "stationary_hazard";
    if (class'APX_MissionPlanner'.static.HasActiveMissionDeadline()
        || class'APX_MissionPlanner'.static.HasBleedingSquadmate(Soldier)
        || class'APX_MissionPlanner'.static.ShouldEvacuate(Soldier))
        return "mission_priority";
    Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Action.AbilityObjectRef.ObjectID));
    if (Ability == none)
        return "action_unavailable";
    AbilityName = Ability.GetMyTemplateName();
    if (class'APX_CombatPlanner'.default.AttackAbilities.Find(AbilityName) != INDEX_NONE
        || class'APX_CombatPlanner'.default.OverwatchAbilities.Find(AbilityName) != INDEX_NONE
        || class'APX_CombatPlanner'.default.HunkerAbilities.Find(AbilityName) != INDEX_NONE)
        return "";
    return "unsupported_winner";
}

/** Compare one rejected impact with the current winner. Repeat the normal
 * action and movement gates, using the free-aim primary target ID of zero.
 */
private function bool QualifyAreaExit(APX_AreaExit Review, AvailableAction Action,
    XComGameState_Unit Winner, float WinningScore, const out array<StateObjectReference> VisibleEnemies,
    APX_ExplosiveCoverKnowledge ExplosionSnapshot, out int RemainingConcealment, out int RemainingCover)
{
    Review.Outcome = "other_winner";
    if (Winner != Review.Source && Winner != Review.Mover)
        return false;
    Review.Outcome = "controller_gate";
    if (HasAmbushStationaryHazard(Review.Source) || HasAmbushStationaryHazard(Review.Mover)
        || !CanUseAreaPlan(Review.Source, Action) || !CanUseAction(Review.Source, Action, INDEX_NONE)
        || !CanUseMove(Review.Mover, Review.Path))
        return false;
    if (!Review.ReadValue(AreaPlanner, Action, VisibleEnemies))
        return false;
    Review.bCompared = true;
    Review.Outcome = "insufficient_gain";
    if (!class'APX_AreaExit'.static.PreferExit(Review.MoveScore, Review.AreaScore, WinningScore)
        || !Review.SaferRoute(ExplosionSnapshot, RemainingConcealment, RemainingCover))
        return false;
    Review.Outcome = "qualified";
    return true;
}

/** Read all retained centers after both actors have been evaluated. Only a
 * verified move can leave this comparison. The normal controller dispatch
 * and next decision retain full authority over the next two actions.
 */
private function bool ApplyAreaExit(APX_AreaExit Review, APX_AidTiming Routes,
    int HistoryIndex, const out array<StateObjectReference> VisibleEnemies,
    APX_ExplosiveCoverKnowledge ExplosionSnapshot, out int RemainingConcealment, out int RemainingCover,
    out XComGameState_Unit BestUnit, out float BestScore, out array<TTile> BestPath)
{
    local AvailableAction Action;
    local int Index;
    local float BestValue, SelectedScore;
    local XComGameState_Unit SelectedUnit;
    local array<TTile> SelectedPath;

    Review.Incumbent = BestScore;
    if (!Review.CurrentWorld())
        Review.Gate = "world_changed";
    else if (VisibleEnemies.Length == 0 || VisibleEnemies.Length > 16)
        Review.Gate = "contact_limit";
    else if (class'APX_ActionEconomy'.static.HasVisibleRulerReaction(BestUnit, VisibleEnemies))
        Review.Gate = "ruler";
    if (Review.Gate != "")
        return false;
    for (Index = 0; Index < Review.Count(); ++Index)
    {
        if (Review.Load(Index, Routes, Action)
            && QualifyAreaExit(Review, Action, BestUnit, BestScore, VisibleEnemies,
                ExplosionSnapshot, RemainingConcealment, RemainingCover)
            && class'APX_AreaExit'.static.ComparisonValue(Review.MoveScore, Review.AreaScore) > BestValue)
        {
            SelectedUnit = Review.Mover;
            SelectedPath = Review.Path;
            SelectedScore = Review.MoveScore;
            BestValue = class'APX_AreaExit'.static.ComparisonValue(Review.MoveScore, Review.AreaScore);
        }
        if (!IsCurrentAidDecision(HistoryIndex) || !Review.CurrentWorld())
        {
            Review.Gate = "state_changed";
            return false;
        }
        if (MissionRecorder != none)
            MissionRecorder.QueueRoutineOverwatchMarker("area_exit_review", Review.Describe());
    }
    if (SelectedUnit == none)
        return false;
    if (!CanUseMove(SelectedUnit, SelectedPath))
    {
        Review.Gate = "move_recheck";
        return false;
    }
    BestUnit = SelectedUnit;
    BestPath = SelectedPath;
    BestScore = SelectedScore;
    return true;
}

/** Summarize the highest ranked cloud proposal and actual pre-dispatch
 * winner from this decision. A later override is not evidence that the
 * selected order had a better score. No action acceptance is inferred.
 */
private static function string DescribePoisonChoice(int Offers, int ExitUnitID, float ExitScore,
    int WinnerID, float WinnerScore, bool bMove, bool bArea, string MovePlanner)
{
    local string Choice, Reason;

    Choice = "action";
    if (bMove)
        Choice = MovePlanner;
    else if (bArea)
        Choice = "area";
    Reason = "other_higher";
    if (bMove && MovePlanner == "poison_escape" && WinnerID == ExitUnitID)
        Reason = "exit_selected";
    else if (WinnerScore == ExitScore)
        Reason = "equal_score";
    else if (WinnerScore < ExitScore)
        Reason = "lower_score_selected";
    return "offers=" $ Offers @ "exit_unit=" $ ExitUnitID @ "exit_score=" $ ExitScore
        @ "winner_unit=" $ WinnerID @ "winner_score=" $ WinnerScore
        @ "selected=" $ Choice @ "comparison=" $ Reason;
}

/** Require the original player and committed history on both sides of any
 * native reads. A pause or manual OFF never becomes a failed submission.
 */
function bool CurrentFireDecision(int HistoryIndex, int PlayerID)
{
    return IsCurrentAidDecision(HistoryIndex) && WorldInfo.Pauser == none && `TACTICALRULES != none
        && PlayerID > 0 && `TACTICALRULES.GetCachedUnitActionPlayerRef().ObjectID == PlayerID
        && `TACTICALRULES.GetLocalClientPlayerObjectID() == PlayerID;
}

/** Recheck the local controller, turn and frozen source at the final send boundary. Retry a stale offer once. */
private function bool PermitSubmission(XComTacticalController PC, APX_OrderGuard Guard,
    XComGameState_Unit Soldier, int HistoryIndex, int PlayerID, bool bMove, const out array<TTile> Path,
    const out AvailableAction Planned, int Slot, bool bArea, const out array<vector> Locations)
{
    if (PC != none && PC.m_XGPlayer != none && PC.m_XGPlayer.ObjectID == PlayerID
        && Guard != none && CurrentFireDecision(HistoryIndex, PlayerID)
        && Guard.Confirm(Soldier, HistoryIndex, bMove, Path, Planned, Slot, bArea, Locations)
        && CurrentFireDecision(HistoryIndex, PlayerID))
        return true;
    UntilDecision = FMax(0.25, DecisionInterval);
    if (CurrentFireDecision(HistoryIndex, PlayerID))
    {
        if (MissionRecorder != none)
            MissionRecorder.Marker("player_order_rejected", "history=" $ HistoryIndex @ "move=" $ bMove);
        if (RejectedSkillFrame == DetonationCaptureFrame)
            StopWithStatus("Player order still unavailable after replanning", StatusNoPlan);
        RejectedSkillFrame = DetonationCaptureFrame;
    }
    return false;
}

/** Issue at most one comparison per committed decision. A cache drift
 * retries ordinary planning once without this optional comparison.
 */
private function APX_FireOrder BeginFireOrder(bool bVisible, int Count)
{
    local APX_FireOrder Order;

    if (bVisible && Count == 2 && DetonationCaptureFrame != none && DetonationCaptureFrame != RejectedFireFrame)
    {
        Order = new(self) class'APX_FireOrder';
        if (FireContext != none && FireContext == OwnedActionContext)
        {
            Order.Previous = FireContext;
            Order.PartnerID = FirePartner;
            Order.BeforeIndex = FireHistory;
        }
    }
    FireContext = none;
    return Order;
}

/** Remember only a confirmed opening. The next decision must first win
 * the ordinary competition again, with current actions and targets.
 */
private function RememberOpening(APX_FireOrder Order, XComGameStateContext_Ability Submitted,
    int SelectedID, int HistoryIndex)
{
    if (!bEnabled || Order == none || Submitted == none)
        return;
    FirePartner = Order.PartnerFor(SelectedID);
    if (FirePartner > 0)
    {
        FireHistory = HistoryIndex;
        FireContext = Submitted;
    }
}

/** Refresh the melee group for this history epoch, distinguishing an immediate punch from pursuit. */
private function MeleeFocusResult ResolveMeleeFocus(StateObjectReference PlayerRef, XComGameState_Player PlayerState,
    XComGameState_BattleData FocusBattle, int FocusStartIndex, int FocusHistoryIndex)
{
    local MeleeFocusResult Result;
    local int FocusTargetID, FocusGroupMembers, FocusLiving, FocusTimer;
    local int FocusPlantPhase, FocusPreviousGroupID;
    local int NativeStrikeAttackerID;
    local TTile FocusTile;
    local float FocusDistance;
    local bool bOpeningContact, bFocusedGoal;
    local bool bNativeStrikeOnly;

    if (BerserkerFocusHistory != `XCOMHISTORY
        || BerserkerFocusStartIndex != FocusStartIndex
        || (FocusBattle != none && BerserkerFocusBattleID != FocusBattle.ObjectID)
        || BerserkerFocusPlayerID != PlayerRef.ObjectID
        || FocusHistoryIndex < BerserkerFocusLastHistory)
    {
        BerserkerFocusGroupID = 0;
        NativeOpeningStrikesThisTurn = 0;
        bPreContactPoisonPrepared = false;
        bRevealedContactPrepared = false;
        EntryDelayOwner = 0;
        EntryDelayTurn = 0;
        // Another battle or a rewind can reuse this turn number, unit ID and tile.
        VisitedPositions.Length = 0;
    }
    BerserkerFocusHistory = `XCOMHISTORY;
    BerserkerFocusStartIndex = FocusStartIndex;
    BerserkerFocusLastHistory = FocusHistoryIndex;
    if (FocusBattle != none)
        BerserkerFocusBattleID = FocusBattle.ObjectID;
    else
        BerserkerFocusBattleID = 0;
    BerserkerFocusPlayerID = PlayerRef.ObjectID;
    FocusTargetID = 0;
    bOpeningContact = false;
    bFocusedGoal = false;
    bNativeStrikeOnly = false;
    NativeStrikeAttackerID = 0;
    if (FocusBattle != none
        && FocusBattle.MapData.ActiveMission.sType == "SabotageTransmitter")
    {
        FocusPreviousGroupID = BerserkerFocusGroupID;
        if (class'APX_BerserkerFocus'.static.SelectSquadContact(
            PlayerRef.ObjectID, FocusPreviousGroupID,
            BerserkerFocusGroupID, FocusTargetID, FocusTile, FocusDistance,
            FocusLiving, FocusGroupMembers))
        {
            FocusPlantPhase = class'APX_PlantInteractionKnowledge'.static.NativePlantObjectivePhase(FocusBattle);
            FocusTimer = class'APX_BerserkerFocus'.static.ReadActiveTimerTurns();
            bFocusedGoal = class'APX_BerserkerFocus'.static.ShouldUseContactGoal(
                class'APX_BerserkerFocus'.default.EnableBerserkerGroupFocus,
                FocusPlantPhase == 1, FocusTimer, PlayerState.PlayerTurnCount,
                FocusDistance, FocusLiving,
                Clamp(class'APX_BerserkerFocus'.default.OpeningContactTurns, 0, 4),
                Clamp(class'APX_BerserkerFocus'.default.MinimumContactTimerTurns, 2, 12),
                FClamp(class'APX_BerserkerFocus'.default.MaximumOpeningContactDistance, 1.0, 24.0));
            bOpeningContact = bFocusedGoal && FocusPlantPhase != 1;
            // The distance threshold limits speculative pursuit. An actual
            // native-legal punch is distinct: it needs no projected path
            // or reserve AP for a future strike. Never replace the X4 route
            // or suppress a relay just because one ready punch exists.
            if (!bFocusedGoal && FocusPlantPhase == 0
                && class'APX_BerserkerFocus'.static.CanPreferNativeOpeningStrike(
                    class'APX_BerserkerFocus'.default.EnableBerserkerGroupFocus,
                    false, FocusTimer, PlayerState.PlayerTurnCount, FocusLiving,
                    Clamp(class'APX_BerserkerFocus'.default.MinimumContactTimerTurns, 2, 12),
                    Clamp(class'APX_BerserkerFocus'.default.OpeningContactTurns, 0, 4),
                    true, NativeOpeningStrikesThisTurn >= 1))
                bNativeStrikeOnly = class'APX_BerserkerFocus'.static.FindNativeOpeningStrike(
                    PlayerRef.ObjectID, FocusTargetID, NativeStrikeAttackerID);
            if (MissionRecorder != none)
                MissionRecorder.Marker("berserker_focus",
                    "phase=" $ (FocusPlantPhase == 1 ? "sweep" :
                        (bOpeningContact ? "contact" : "objective"))
                    @ "group=" $ BerserkerFocusGroupID
                    @ "target=" $ FocusTargetID
                    @ "members=" $ FocusGroupMembers
                    @ "living=" $ FocusLiving
                    @ "distance=" $ FocusDistance
                    @ "timer=" $ FocusTimer
                    @ "native_strike_ready=" $ string(bNativeStrikeOnly)
                    @ "native_strikes_this_turn=" $ NativeOpeningStrikesThisTurn);
        }
        else
            BerserkerFocusGroupID = 0;
    }
    else
        BerserkerFocusGroupID = 0;

    Result.FocusTargetID = FocusTargetID;
    Result.NativeStrikeAttackerID = NativeStrikeAttackerID;
    Result.bFocusedGoal = bFocusedGoal;
    Result.bOpeningContact = bOpeningContact;
    Result.bNativeStrikeOnly = bNativeStrikeOnly;
    return Result;
}

/** Resolve a revealed ranged contact independently of the sabotage opening, clearing stale groups. */
private function bool ResolveRangedFocus(StateObjectReference PlayerRef, XComGameState_BattleData FocusBattle,
    int FocusStartIndex, int FocusHistoryIndex, out int RangedTargetID)
{
    local int RangedPreviousGroupID, RangedMembers, RangedLiving;
    local TTile RangedTile;
    local float RangedDistance;
    local bool bRangedFocusGoal, bRangedConcealed;

    // A separate current-contact goal for already revealed ranged squads.
    // No speculative pod activation: only native player-visible members
    // qualify; the same snapshot is reused for every allied decision.
    if (RangedFocusHistory != `XCOMHISTORY
        || RangedFocusStartIndex != FocusStartIndex
        || (FocusBattle != none && RangedFocusBattleID != FocusBattle.ObjectID)
        || RangedFocusPlayerID != PlayerRef.ObjectID
        || FocusHistoryIndex < RangedFocusLastHistory)
        RangedFocusGroupID = 0;
    RangedFocusHistory = `XCOMHISTORY;
    RangedFocusStartIndex = FocusStartIndex;
    if (FocusBattle != none)
        RangedFocusBattleID = FocusBattle.ObjectID;
    else
        RangedFocusBattleID = 0;
    RangedFocusPlayerID = PlayerRef.ObjectID;
    RangedFocusLastHistory = FocusHistoryIndex;
    RangedTargetID = 0;
    bRangedFocusGoal = false;
    if (FocusBattle != none
        && FocusBattle.MapData.ActiveMission.sType != "SabotageTransmitter"
        && !class'APX_MissionPlanner'.static.HasActiveMissionDeadline())
    {
        bRangedConcealed = class'APX_SquadPlanner'.static.SquadIsConcealed(PlayerRef.ObjectID);
        if (!bRangedConcealed)
        {
            RangedPreviousGroupID = RangedFocusGroupID;
            if (class'APX_RevealedFocus'.static.SelectContact(
                PlayerRef.ObjectID, RangedPreviousGroupID, RangedFocusGroupID,
                RangedTargetID, RangedTile, RangedLiving, RangedDistance, RangedMembers))
            {
                bRangedFocusGoal = class'APX_RevealedFocus'.static.CanFocus(
                    class'APX_RevealedFocus'.default.EnableRevealedGroupFocus,
                    class'APX_FullIntel'.default.EnableFullIntel,
                    bRangedConcealed, false, false, RangedLiving);
                if (bRangedFocusGoal && MissionRecorder != none)
                    MissionRecorder.Marker("revealed_focus",
                        "group=" $ RangedFocusGroupID
                        @ "target=" $ RangedTargetID
                        @ "members_visible=" $ RangedMembers
                        @ "ranged=" $ RangedLiving
                        @ "distance=" $ RangedDistance);
            }
        }
    }
    if (!bRangedFocusGoal)
    {
        RangedFocusGroupID = 0;
        RangedTargetID = 0;
    }
    return bRangedFocusGoal;
}

/** Allocate each long-lived planner only on its first enabled decision.
 * The current player and turn are still refreshed after allocation.
 */
private function EnsureDecisionPlanners()
{
    if (ExploreUnseenMap && ExplorationPlanner == none)
        ExplorationPlanner = new(self) class'APX_ExplorationPlanner';
    if (UseExplosiveGrenades && AreaPlanner == none)
        AreaPlanner = new(self) class'APX_AreaAttackPlanner';
    if (PatrolAmbushPlanner == none)
        PatrolAmbushPlanner = new(self) class'APX_PatrolAmbushPlanner';
    if (RouteTempo == none)
        RouteTempo = new(self) class'APX_RouteTempo';
}

/** Compare legal squad actions for the current decision, then submit one action through the native controller. */
function MakeDecision(XComTacticalController PC)
{
    local MeleeFocusResult MeleeFocus;
    local DecisionDispatch Plan;
    local name AreaInput;
    local int AreaIndex;
    local XComGameState_Unit UnitState, BestUnit, AmbushUnit, PreContactUnit, AlternatePreContactUnit;
    local XComGameState_Player PlayerState;
    local XComGameState_BattleData FocusBattle;
    local APX_ExplosiveCoverKnowledge ExplosionSnapshot;
    local APX_AidTiming AidTiming;
    local APX_PairOpening PairOpening;
    local string PairDetail;
    local APX_AreaExit AreaExits;
    local APX_LastSoldier LastSoldier;
    local APX_ConeSupport ConeTeam;
    local APX_StandingShot UnitShots;
    local float LastShotScore;
    local APX_BindReload BindReload, UnitBindReload;
    local int BindChoice;
    local XComGameState_Ability Ability;
    local StateObjectReference PlayerRef, AmbushPatrolRef;
    local AvailableAction Candidate, BestAction, AmbushAction, PatrolReaction;
    local int MobilityUnitID;
    local TTile MobilityDestination;
    local RoutineOverwatchPosition UnitOverwatchPosition, OverwatchPosition, FormationArm;
    local SearchRefill SearchReview;
    local XComWorldData SearchWorld;
    local int SearchRebuilds;
    local bool bPreferRefill;
    local array<TTile> CandidatePath, BestPath, AmbushPath, PatrolApproachPath;
    local array<TTile> DeferredBudgetPrefix, RoutineBlockedEndpoints, PreContactPath, AlternatePreContactPath;
    local array<StateObjectReference> DelayedThreatEnemies;
    local APX_ControlledGrenadeThreat ControlledGrenades;
    local array<TTile> UnitBudgetPreparationPath, BudgetPreparationPath;
    local float DeferredBudgetScore, PreContactScore, PreContactComparedScore, AlternatePreContactScore;
    local float UnitBudgetPreparationScore, BudgetPreparationScore;
    local TTile UnitBudgetPreparationGoal, BudgetPreparationGoal;
    local XComGameState_Unit BudgetPreparationUnit, ShortPreparationPartner, SweepRecoveryUnit;
    local array<TTile> FailedSweepGoal;
    local array<SweepRecoveryOption> SweepOptions;
    local array<int> SweepRiskActors;
    local SweepRecoveryOption RepeatSweep;
    local float RepeatGain;
    local int ComparedRepeatArmID;
    local TTile SweepRecoveryMarker;
    local string FailedSweepReason;
    local int ShortPreparationShooter, ShortPreparationSteps, ShortPreparationEndpoints;
    local string ShortPreparationGate, ShortWeaponEvidence;
    local bool bShortPreparationCompared;
    local int ShortPreparationApproach;
    local bool bRoutineReloadPolicy, bSquadReloadPriorityVeto;
    local int iConditionalPaidReload;
    local AvailableAction OrdinaryCombatAction, PendingCombatAction;
    local int OrdinaryCombatTarget, PendingCombatTarget;
    local float OrdinaryCombatScore, PendingCombatScore, CombatEntryBestScore;
    local bool bMissionMoveAccepted;
    local array<vector> CandidateLocations, BestLocations;
    local vector CandidateAim, BestAim;
    local int TargetIndex, BestTargetIndex, AmbushTargetIndex, RescuePatientID, MedicalPatientID;
    local int PatrolReactionIndex, PatrolApproachUnitID;
    local int PatrolReactionUnitID, PatrolReactionAbilityID;
    local TTile PatrolApproachDestination, CandidateRouteGoal, BestRouteGoal;
    local TTile SelectedRouteDestination, PreContactGoal, AlternatePreContactGoal;
    local int SelectedRouteUnitID;
    local int iCandidateRoutine, iCandidateFirstBlue, iCandidateEmergencyRoute;
    local bool bSelectedRoute, bSelectedFirstBlue;
    local int RemainingConcealmentChecks, RemainingCoverChecks;
    local int RemainingContactGroups, RemainingContactMembers;
    local int RemainingContactDetectors, RemainingContactTiles, RemainingContactLOS;
    local int RemainingRoutineContactChecks, RoutineContactAllowance;
    local int MeleeContactChecks, AdditionalMeleeGroupID;
    local string MeleeContactEvidence, StasisEvidence;
    local APX_TargetAlternative TargetReview;
    local APX_AidReview AidReview;
    local bool bObservedAid;
    local APX_FireOrder FireOrder;
    local APX_ContactApproach Approach;
    local APX_AidExposure PullView;
    local string PullEvidence;
    local APX_RegenerationChoice RegenReview;
    local int PoisonExitOffers, PoisonExitUnitID;
    local float PoisonExitScore;
    local array<int> MeleeObservedUnits;
    local RecentContact ObservedContact;
    local int RoutineUnitsRemaining, RoutineTileAllowance, RoutineTilesBefore, ContactTileReserve;
    local string SecondContactDetail, CandidateContactEvidence, DeferredContactEvidence, BestMissionContactEvidence;
    local APX_ContactEnvelope TileMap;
    local string PreContactEvidence, PreContactReason, AlternatePreContactEvidence;
    local string PreContactRetryStage, BudgetPreparationObservation;
    local int PreContactRetrySteps, PreContactRetryTilesBefore;
    local int UnitPreparationRank, SquadPreparationRank, SquadPreparationUnitID;
    local string UnitPreparationStage, SquadPreparationStage;
    local float UnitPreparationScore, SquadPreparationScore;
    local bool bReadyObjectiveCandidate, bAnyReadyObjective, bPreContactChoice;
    local bool bPenalizedMissionMove;
    local float UnadjustedMissionMoveScore;
    local int iUseAlternatePreContact;
    local int RemainingTempoCoverChecks, RemainingMedicalSamples;
    local array<StateObjectReference> ContactSnapshotUnits, ContactSnapshotInteractives;
    local string ContactSnapshotReason, PatrolSelectionEvidence;
    local bool bContactSnapshotReady, bContactSnapshotComplete;
    local int FocusTargetID;
    local int FocusHistoryIndex, FocusStartIndex;
    local int NativeStrikeAttackerID;
    local int CivilianMargin, FinalCivilianThreatID, CivilianProbes, CivilianCandidateID, CivilianApproachID;
    local float CivilianApproachScore;
    local int CivilianOffer, CivilianMedicalComparisons, CivilianMedicalChecks, CivilianProbesBefore;
    local int CivilianReserve;
    local APX_CivilianDelay CivilianDelay;
    local array<CivilianRetryOption> CivilianOptions;
    local CivilianRetryOption CivilianOption;
    local XComGameState_Unit CivilianRescuer;
    local string CivilianRetryReason, CivilianRetryChoice, CivilianCandidateKind, CivilianApproachKind;
    local string CivilianMedicalEvidence;
    local array<StateObjectReference> RescueCivilians;
    local array<TTile> RescueCivilianTiles;
    local string CivilianEvidence;
    local int RangedTargetID;
    local TTile AmbushPatrolWaypoint;
    local float Score, BestScore, AmbushScore, PatrolReactionScore, PatrolApproachScore;
    local bool bMove, bArea, bHavePlan, bCanExplore, bCombatThreats;
    local bool bVisibleThreats, bContactSearch, bCandidateMove, bRescueMove, bGrenadeCandidate, bSearchPressure;
    local bool bOpeningContact, bFocusedGoal, bRangedFocusGoal;
    local bool bPatrolRefreshed, bPatrolActive, bSelectedPatrolMove, bSelectedPatrolReaction;
    local bool bCoordinateOpening;
    local string AmbushReadiness, AmbushOpenReason, AmbushOutcome;
    local APX_ContactEnvelope RevealMap;
    local int AmbushReactionLimit;
    local bool bPostOpeningCheck, bPostOpeningCoverMove;
    local bool bSquadUrgentHealAvailable, bCompareTimedObjective, bTimedMoveFound;
    local int TimedNativeTimer;
    local string TimedMoveReason;
    local string PatrolReason, PatrolApproachReason, BestMovePlanner, MissionMovePlanner;
    local string MissionMoveDiagnostic, MissionMoveOutcome, MoveStopDiagnostic;
    local array<string> MoveStopDiagnostics;
    local int MoveStopOmitted, MoveStopIndex;
    local XComGameState_Unit PatrolSupporter, PatrolScout;
    local bool bNativeStrikeOnly;
    local bool bRoutineOverwatchContext, bSweepReserve;
    local string SweepReserveGate;
    local bool bRoutineOverwatchHold, bContactReactionSelected, bEntryDelay;
    local int RevealedContactSlot;
    local APX_SquadPlanner ContactOpening;
    local float ContactArmValue;
    local int RoutinePositionChoice;
    local string RoutinePositionEvidence;

    // Shared by every unit and every movement/preparation/loot search below.
    RemainingConcealmentChecks = 6;
    // Prefix and local cover inspections share one decision budget across units.
    RemainingCoverChecks = 6;
    RemainingMedicalSamples = 128;
    CivilianMedicalComparisons = 6;
    CivilianMedicalChecks = 48;
    RemainingContactGroups = Clamp(class'APX_ContactEnvelope'.default.MaxGroups, 1, 32);
    RemainingContactMembers = Clamp(class'APX_ContactEnvelope'.default.MaxMembers, 1, 128);
    RemainingContactDetectors = Clamp(class'APX_ContactEnvelope'.default.MaxDetectors, 1, 64);
    // Routine mission prefixes/local routes have a separate pair-work limit;
    // patrol and objective recovery keep their existing detector allowance.
    // All consumers still share the same tile and native LOS ceilings.
    RemainingRoutineContactChecks = class'APX_ContactEnvelope'.static.RoutineDetectorBudget(
        class'APX_ContactEnvelope'.default.MaxRoutineDetectorChecks);
    RemainingContactTiles = Clamp(class'APX_ContactEnvelope'.default.MaxTiles, 2, 128);
    ContactTileReserve = class'APX_ContactEnvelope'.static.ContactReserve(RemainingContactTiles);
    RemainingContactLOS = Clamp(class'APX_ContactEnvelope'.default.MaxLOS, 1, 512);
    RemainingTempoCoverChecks = Clamp(
        class'APX_RouteTempo'.default.MaxTempoCoverChecks, 1, 64);
    PlayerRef = `TACTICALRULES.GetCachedUnitActionPlayerRef();
    PlayerState = XComGameState_Player(`XCOMHISTORY.GetGameStateForObjectID(PlayerRef.ObjectID));
    if (PlayerState == none || PC.m_XGPlayer == none
        || PC.m_XGPlayer.ObjectID != PlayerRef.ObjectID)
        return;
    RefreshRoutineOverwatch(PlayerRef.ObjectID, PlayerState.PlayerTurnCount);
    RefreshAreaRejectionScope(PlayerRef.ObjectID, PlayerState.PlayerTurnCount);
    if (PlayerState.PlayerTurnCount != LastTurn)
    {
        LastTurn = PlayerState.PlayerTurnCount;
        FireContext = none;
        RejectedFireFrame = none;
        RejectedContactFrame = none;
        RejectedSkillFrame = none;
        ActionsThisTurn = 0;
        MeaningfulActionsThisTurn = 0;
        bRevealedContactPrepared = false;
        ActionUses.Length = 0;
        VisitedPositions.Length = 0;
        // Toggle may reset LastTurn midway through the same pending/confirmed
        // turn. Keep that ticket so OFF/ON cannot submit SkipTurn twice.
        if (!EndTurnTicketIsCurrent() || EndTurnPlayerID != PlayerRef.ObjectID
            || EndTurnPlayerTurn != PlayerState.PlayerTurnCount)
            ResetEndTurnRequest();
        AmbushPreparationActions = 0;
        NativeOpeningStrikesThisTurn = 0;
        bPreContactPoisonPrepared = false;
    }
    if (bEndTurnPending || bEndTurnRequested)
        return;
    if (ActionsThisTurn >= Max(1, MaxActionsPerTurn))
    {
        StopWithStatus("Per-turn action budget reached", StatusLimit);
        return;
    }
    EnsureDecisionPlanners();
    RouteTempo.Refresh(PlayerRef.ObjectID, PlayerState.PlayerTurnCount);
    // One squad-wide native readiness snapshot. Another medic's actual
    // urgent heal must beat a speculative approach by this candidate medic.
    bSquadUrgentHealAvailable = class'APX_MedicalApproach'.static.HasUrgentSquadHealNow(
        PlayerRef.ObjectID);
    if (MissionRecorder != none)
    {
        MissionRecorder.BeginDecision();
        RegenReview = new(self) class'APX_RegenerationChoice';
    }

    // One bounded read-only group selection. The retained group survives
    // regular history changes, but not battle change, rewind or manual OFF.
    FocusHistoryIndex = `XCOMHISTORY.GetCurrentHistoryIndex();
    if (FireContext != none && FireContext == OwnedActionContext && FocusHistoryIndex == FireHistory)
    {
        UntilDecision = FMax(0.25, DecisionInterval);
        return;
    }
    CaptureDetonationDecision(PlayerRef.ObjectID, FocusHistoryIndex, DelayedThreatEnemies);
    Approach = new(self) class'APX_ContactApproach';
    Approach.Begin();
    FocusStartIndex = `XCOMHISTORY.FindStartStateIndex();
    FocusBattle = XComGameState_BattleData(`XCOMHISTORY.GetSingleGameStateObjectForClass(
        class'XComGameState_BattleData', true));
    if (SweepReserve == none)
        SweepReserve = new(self) class'APX_SweepReserve';
    SweepReserve.Observe(`XCOMHISTORY, FocusBattle, PlayerRef.ObjectID, PlayerState.PlayerTurnCount);
    if (RepeatRisk == none)
        RepeatRisk = new(self) class'APX_RepeatGrenadeRisk';
    RepeatRisk.Refresh(PlayerRef.ObjectID, PlayerState.PlayerTurnCount, FocusHistoryIndex,
        FocusStartIndex, (FocusBattle != none ? FocusBattle.ObjectID : 0));
    CivilianMargin = -1;
    CivilianApproachKind = "none";
    if (class'APX_CivilianRescueKnowledge'.static.RescueObjectivePhase(FocusBattle) == 1
        && class'APX_CivilianRescueKnowledge'.static.ReadRescueOptions(
            `XCOMHISTORY, FocusHistoryIndex, FocusBattle, CivilianMargin, FinalCivilianThreatID,
            RescueCivilians, RescueCivilianTiles, CivilianEvidence))
    {
        // Preserve four side approaches in addition to the six ordinary scans.
        if (CivilianMargin <= 1)
            CivilianReserve = 4;
        CivilianProbes = 24;
    }
    bPostOpeningCheck = MissionRecorder != none && PatrolAmbushPlanner.HasResolvedOpening(
        OwnedActionContext, FocusBattle, PlayerRef.ObjectID, PlayerState.PlayerTurnCount, FocusHistoryIndex);
    bPostOpeningCoverMove = false;
    // Once per decision, report the squad policy, not one event per path or
    // per soldier. VIP/civilian exceptions can still evacuate independently.
    if (MissionRecorder != none && FocusBattle != none
        && class'XComGameState_EvacZone'.static.GetEvacZone(eTeam_XCom) != none
        && class'APX_MissionPlanner'.static.SquadEvacuationReason(FocusBattle)
            == 'required_tactical_objective_pending')
        MissionRecorder.Marker("evacuation_blocked",
            "scope=ordinary_squad reason=required_tactical_objective_pending"
            @ "turn=" $ PlayerState.PlayerTurnCount
            @ "history=" $ FocusHistoryIndex);
    MeleeFocus = ResolveMeleeFocus(PlayerRef, PlayerState, FocusBattle, FocusStartIndex, FocusHistoryIndex);
    FocusTargetID = MeleeFocus.FocusTargetID;
    NativeStrikeAttackerID = MeleeFocus.NativeStrikeAttackerID;
    bFocusedGoal = MeleeFocus.bFocusedGoal;
    bOpeningContact = MeleeFocus.bOpeningContact;
    bNativeStrikeOnly = MeleeFocus.bNativeStrikeOnly;
    bRangedFocusGoal = ResolveRangedFocus(PlayerRef, FocusBattle, FocusStartIndex, FocusHistoryIndex, RangedTargetID);

    bVisibleThreats = RefreshContacts(PlayerRef.ObjectID, PlayerState.PlayerTurnCount);
    FireOrder = BeginFireOrder(bVisibleThreats, DelayedThreatEnemies.Length);
    // Same visible pair as FireOrder. A third active squadmate or a
    // stationary sniper must not hide an otherwise legal partner.
    if (FireOrder != none && class'APX_ConeSupport'.static.Relevant(DelayedThreatEnemies))
        ConeTeam = new(self) class'APX_ConeSupport';
    if (MissionRecorder != none || FireOrder != none || bVisibleThreats)
    {
        TargetReview = new(self) class'APX_TargetAlternative';
        TargetReview.ComboCivilianMargin = CivilianMargin;
        if (bRangedFocusGoal)
            TargetReview.ComboFocusID = RangedTargetID;
    }
    PruneObservedDefeats(PlayerRef.ObjectID);
    bContactSearch = !bVisibleThreats && RecentContacts.Length > 0;
    bCombatThreats = bVisibleThreats || bContactSearch;
    bSearchPressure = bContactSearch && (CivilianMargin >= 0
        || class'APX_MissionPlanner'.static.HasActiveMissionDeadline());
    if (bCombatThreats)
    {
        bRevealedContactPrepared = false;
        SweepReserve.BreakCycle();
        RoutineOverwatch.ExcludeFromStreak();
    }
    if (!bCombatThreats)
        bSquadReloadPriorityVeto = HasSquadReloadPriorityVeto(PlayerRef.ObjectID);
    // Read the current installed timer once per squad decision, not a
    // speculative future clock. The selection only concerns BerserkerMP X4.
    TimedNativeTimer = -1;
    if (FocusBattle != none
        && FocusBattle.MapData.ActiveMission.sType == "SabotageTransmitter")
        TimedNativeTimer = class'APX_BerserkerFocus'.static.ReadActiveTimerTurns();
    if (bContactSearch && MissionRecorder != none)
        MissionRecorder.Marker("recent_contacts", "count=" $ RecentContacts.Length);

    ExplosionSnapshot = new(self) class'APX_ExplosiveCoverKnowledge';
    if (bVisibleThreats && RejectedEnvironmentFrame != FocusHistoryIndex + 1)
    {
        ExplosionSnapshot.Environment = new(self) class'APX_EnvironmentTarget';
        ExplosionSnapshot.Environment.BeginDecision(FocusHistoryIndex);
    }
    if (bVisibleThreats && DelayedThreatEnemies.Length > 0 && !bSquadUrgentHealAvailable
        && CivilianMargin < 0 && IsCurrentAidDecision(FocusHistoryIndex))
        AidTiming = new(self) class'APX_AidTiming';
    if (AidTiming != none && bRangedFocusGoal)
        AidTiming.StationaryFocusID = RangedTargetID;
    if (bVisibleThreats && UseExplosiveGrenades && AreaPlanner != none)
    {
        AreaExits = new(self) class'APX_AreaExit';
        AreaExits.Begin();
        if (DelayedThreatEnemies.Length == 0)
            AreaExits.Gate = "no_contacts";
        else if (bSquadUrgentHealAvailable)
            AreaExits.Gate = "urgent_heal";
        else if (CivilianMargin >= 0)
            AreaExits.Gate = "civilian_priority";
        else if (AidTiming == none)
            AreaExits.Gate = "stale_frame";
    }
    BestScore = -10000.0;
    // Start the squad decision with empty immediate and deferred preparation candidates.
    if (AidTiming != none && RejectedContactFrame != DetonationCaptureFrame)
    {
        PairOpening = new(self) class'APX_PairOpening';
        PairOpening.Begin(self, Approach, AidTiming, FocusHistoryIndex, PlayerRef.ObjectID);
    }
    PreContactUnit = none;
    PreContactPath.Length = 0;
    PreContactScore = 0.0;
    PreContactEvidence = "";
    AlternatePreContactUnit = none;
    AlternatePreContactScore = 0.0;
    iUseAlternatePreContact = 0;
    BudgetPreparationUnit = none;
    BudgetPreparationObservation = "";
    if (!bVisibleThreats && !bContactSearch)
        RoutineUnitsRemaining = CountRoutineContactUnits(PlayerRef.ObjectID);
    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', UnitState)
    {
        if (UnitState.GetAssociatedPlayerID() != PlayerRef.ObjectID
            || UnitState.GetTeam() != eTeam_XCom || !UnitState.IsAlive()
            || UnitState.GetMyTemplate().bIsCosmetic)
            continue;

        // Contacts remain relevant after the last soldier spends their AP.
        bCombatThreats = bCombatThreats
            || class'APX_MissionPlanner'.static.HasCombatThreats(UnitState);
        if (bCombatThreats)
            RoutineOverwatch.ExcludeFromStreak();
        if (!UnitState.IsAbleToAct())
            continue;
        if (CivilianMargin >= 0 && CivilianDelay == none
            && class'APX_SquadPlanner'.static.IsLocalSoldier(UnitState, PlayerRef.ObjectID))
        {
            CivilianDelay = new(self) class'APX_CivilianDelay';
            CivilianDelay.SetWindow(CivilianMargin, ObserveRescuePace(PlayerRef.ObjectID,
                PlayerState.PlayerTurnCount, CivilianMargin, FocusHistoryIndex));
            CivilianDelay.Begin(self, FocusHistoryIndex, PlayerRef.ObjectID, UnitState, RescueCivilians,
                bSquadUrgentHealAvailable || bNativeStrikeOnly, FinalCivilianThreatID);
        }
        if (PairOpening != none)
            PairOpening.ObserveActor(UnitState);
        if (FireOrder != none)
            FireOrder.CountActor(UnitState);
        UnitOverwatchPosition.UnitID = 0;
        if (RoutineUnitsRemaining > 0)
            --RoutineUnitsRemaining;
        if (!bContactSnapshotReady)
        {
            // One contact snapshot per controller decision, shared by all
            // own units and route candidates; unknown cannot certify Clear.
            bContactSnapshotReady = true;
            if (IsCurrentAidDecision(FocusHistoryIndex))
            {
                PullView = class'APX_AidExposure'.static.CaptureMovement(UnitState, FocusHistoryIndex);
                if (AidTiming != none)
                    AidTiming.SharedPulls = PullView;
            }
            PatrolScout = UnitState;
            if (bVisibleThreats && CivilianMargin < 0 && !bSquadUrgentHealAvailable
                && RepeatRisk != none && IsCurrentAidDecision(FocusHistoryIndex))
                RepeatRisk.Prepare(UnitState, DelayedThreatEnemies, DetonationHazards);
            bContactSnapshotComplete = class'APX_ContactEnvelope'.static.BuildSnapshot(
                UnitState, ContactSnapshotUnits, ContactSnapshotInteractives,
                ContactSnapshotReason, RemainingContactGroups, RemainingContactMembers,
                AmbushPatrolRef, AmbushPatrolWaypoint, PatrolSelectionEvidence);
            // One probe across the whole decision, charged to the same
            // routine pair, tile and LOS pools as ordinary route assessment.
            if (bContactSnapshotComplete && !bSquadUrgentHealAvailable)
            {
                MeleeContactChecks = 1;
                // RefreshContacts already discarded expired observations.
                foreach RecentContacts(ObservedContact)
                    MeleeObservedUnits.AddItem(ObservedContact.UnitID);
            }
            if (MissionRecorder != none)
                MissionRecorder.Marker("contact_snapshot",
                    "complete=" $ string(bContactSnapshotComplete)
                    @ "reason=" $ ContactSnapshotReason
                    @ "detectors=" $ ContactSnapshotUnits.Length
                    @ "interactives=" $ ContactSnapshotInteractives.Length
                    @ "patrol_selection=" $ PatrolSelectionEvidence);
        }
        if (!bPatrolRefreshed)
        {
            bPatrolRefreshed = true;
            bPatrolActive = PatrolAmbushPlanner.Refresh(UnitState,
                PlayerState.PlayerTurnCount, AmbushPatrolRef, AmbushPatrolWaypoint,
                bContactSnapshotComplete,
                class'APX_MissionPlanner'.static.HasActiveMissionDeadline()
                || class'APX_MissionPlanner'.static.HasBleedingSquadmate(UnitState)
                || class'APX_MissionPlanner'.static.ShouldEvacuate(UnitState),
                PatrolReason, MissionRecorder);
            if (MissionRecorder != none)
                MissionRecorder.Marker("patrol_ambush_state",
                    "phase=" $ string(PatrolAmbushPlanner.CurrentPhase())
                    @ "group=" $ PatrolAmbushPlanner.CurrentGroupID()
                    @ "turn=" $ PlayerState.PlayerTurnCount
                    @ "history=" $ `XCOMHISTORY.GetCurrentHistoryIndex()
                    @ "reason=" $ PatrolReason
                    @ "selection=" $ PatrolSelectionEvidence
                    @ "completed_waits=" $ PatrolAmbushPlanner.ConfirmedWaitCount()
                    @ "horizon=variants_unknown");
        }
        if (bCombatThreats || bPatrolActive || PatrolAmbushPlanner.HasActiveStaging())
            RoutineOverwatch.ExcludeFromStreak();
        UnitBindReload = none;
        // Fresh per actor, even without recording. A rejected combat scan
        // cannot supply another actor's alternative to the route comparison.
        UnitShots = none;
        if (bVisibleThreats && LastSoldier == none && DelayedThreatEnemies.Length > 0
            && DelayedThreatEnemies.Length <= 8 && class'APX_LastSoldier'.static.IsAlone(UnitState))
            UnitShots = new(self) class'APX_StandingShot';
        // Do not change reload timing in actual/recent combat, an active
        // preparation, or an emergency. All action candidates remain native.
        bRoutineReloadPolicy = !bCombatThreats && !bPatrolActive
            && !PatrolAmbushPlanner.HasActiveStaging() && !bSquadUrgentHealAvailable
            && !class'APX_MissionPlanner'.static.HasActiveMissionDeadline()
            && !class'APX_MissionPlanner'.static.HasBleedingSquadmate(UnitState)
            && !class'APX_MissionPlanner'.static.ShouldEvacuate(UnitState)
            && !bSquadReloadPriorityVeto;
        // Observe native non-unit slots before the mission-objective gate filters them.
        if (MissionRecorder != none)
            MissionRecorder.ObserveEnvironmentTargets(UnitState, FocusHistoryIndex);
        CombatEntryBestScore = BestScore;
        AidReview = none;
        if (MissionRecorder != none)
            AidReview = class'APX_AidReview'.static.Open(self, UnitState, FocusHistoryIndex);
        if (class'APX_CombatPlanner'.static.ChooseAction(UnitState, Candidate,
            TargetIndex, Score, bSquadOverwatchSafe, bContactSearch,
            ((bFocusedGoal || (bNativeStrikeOnly
                && UnitState.ObjectID == NativeStrikeAttackerID)) ? FocusTargetID : 0),
            bOpeningContact, (bRangedFocusGoal ? RangedTargetID : 0),
            bNativeStrikeOnly && UnitState.ObjectID == NativeStrikeAttackerID,
            bRoutineReloadPolicy, OrdinaryCombatAction, OrdinaryCombatTarget,
            OrdinaryCombatScore, iConditionalPaidReload, ExplosionSnapshot,
            ContactSnapshotUnits, MeleeObservedUnits, FocusHistoryIndex,
            MeleeContactChecks, RemainingRoutineContactChecks, RemainingContactTiles,
            RemainingContactLOS, AdditionalMeleeGroupID, CivilianMargin, FinalCivilianThreatID,
            RescueCivilianTiles, MeleeContactEvidence, AmbushPatrolRef.ObjectID, StasisEvidence, TargetReview, RegenReview,
            UnitShots, PullView, AidReview, MissionRecorder, PairOpening, CivilianDelay)
            && iConditionalPaidReload == 0)
        {
            if (ConeTeam != none)
                ConeTeam.Capture(self, TargetReview, UnitState, Candidate, TargetIndex, DelayedThreatEnemies);
            if (FireOrder != none)
                FireOrder.Capture(self, TargetReview, UnitState, Candidate, TargetIndex);
            Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Candidate.AbilityObjectRef.ObjectID));
            if (Ability != none && class'APX_CombatPlanner'.default.OverwatchAbilities.Find(
                Ability.GetMyTemplateName()) != INDEX_NONE)
            {
                UnitOverwatchPosition.UnitID = UnitState.ObjectID;
                UnitOverwatchPosition.ArmAction = Candidate;
                UnitOverwatchPosition.TargetIndex = TargetIndex;
            }
            // A distant, unsupported opening shot was previously selected
            // solely by damage value. Allow safe moves/overwatch to compete
            // before revealing an otherwise concealed squad.
            Score = class'APX_MissionPlanner'.static.ApplyConstructiveSoftPenalty(Score,
                class'APX_SquadPlanner'.static.UnsupportedOpeningPenaltyForAction(
                    UnitState, Candidate, TargetIndex));
            if (PairOpening != none)
                PairOpening.NoteWinner(UnitState, Candidate, TargetIndex, Score);
            if (TargetReview != none && bVisibleThreats)
                TargetReview.RememberSource(UnitState, Candidate, TargetIndex, Score);
            // A previous actor may have outscored this reload while the
            // wounded actor's own movement has yet to compete.
            if (bVisibleThreats && DelayedThreatEnemies.Length > 0 && IsCurrentAidDecision(FocusHistoryIndex)
                && class'APX_BindReload'.static.IsCandidate(UnitState, Candidate))
            {
                UnitBindReload = new(self) class'APX_BindReload';
                UnitBindReload.UnitID = UnitState.ObjectID;
                UnitBindReload.ReloadAction = Candidate;
                UnitBindReload.ReloadIndex = TargetIndex;
                UnitBindReload.ReloadScore = Score;
                if (bRangedFocusGoal)
                    UnitBindReload.FocusID = RangedTargetID;
            }
            if (TraceCandidateAction(UnitState, "combat", Candidate, TargetIndex, Score, TargetReview)
                && Score > BestScore && CanUseAction(UnitState, Candidate, TargetIndex))
            {
                BestAction = Candidate;
                BestTargetIndex = TargetIndex;
                BestScore = Score;
                BestUnit = UnitState;
                if (TargetReview != none)
                    TargetReview.BindWinner(BestUnit, BestAction, BestTargetIndex, BestScore);
                bMove = false;
                bArea = false;
                BestLocations.Length = 0;
                bHavePlan = true;
            bSelectedRoute = false;
            }
        }
        if (MeleeContactEvidence != "" && MissionRecorder != none)
            MissionRecorder.Marker("melee_route_contact",
                "unit=" $ UnitState.ObjectID @ "group=" $ AdditionalMeleeGroupID
                @ "history=" $ FocusHistoryIndex @ MeleeContactEvidence);
        if (TargetReview != none)
            TargetReview.FlushRevival(MissionRecorder, UnitState.ObjectID);
        if (AidReview != none && MissionRecorder != none)
        {
            AidReview.Queue(MissionRecorder);
            bObservedAid = true;
        }
        if (StasisEvidence != "" && MissionRecorder != none)
            MissionRecorder.Marker("stasis_evaluation", "unit=" $ UnitState.ObjectID @ StasisEvidence);
        if (iConditionalPaidReload > 0)
        {
            // Preserve the original winner and the independent ordinary
            // winner before the other planners reuse these candidate locals.
            PendingCombatAction = Candidate;
            PendingCombatTarget = TargetIndex;
            PendingCombatScore = Score;
        }
        bReadyObjectiveCandidate = class'APX_MissionPlanner'.static.ChooseInteraction(UnitState, Candidate, TargetIndex, Score);
        bAnyReadyObjective = bAnyReadyObjective || bReadyObjectiveCandidate;
        if (bReadyObjectiveCandidate
            && TraceCandidateAction(UnitState, "interaction", Candidate, TargetIndex, Score)
            && Score > BestScore && CanUseAction(UnitState, Candidate, TargetIndex))
        {
            BestAction = Candidate;
            BestTargetIndex = TargetIndex;
            BestScore = Score;
            BestUnit = UnitState;
            bMove = false;
            bArea = false;
            BestLocations.Length = 0;
            bHavePlan = true;
            bSelectedRoute = false;
        }
        if (class'APX_MissionPlanner'.static.ChooseLootInteraction(UnitState, Candidate, TargetIndex, Score)
            && TraceCandidateAction(UnitState, "loot", Candidate, TargetIndex, Score)
            && Score > BestScore && CanUseAction(UnitState, Candidate, TargetIndex))
        {
            BestAction = Candidate;
            BestTargetIndex = TargetIndex;
            BestScore = Score;
            BestUnit = UnitState;
            bMove = false;
            bArea = false;
            BestLocations.Length = 0;
            bHavePlan = true;
            bSelectedRoute = false;
        }
        CandidateLocations.Length = 0;
        if (AutoPlaceEvac && class'APX_EvacPlanner'.static.ChoosePlacement(
            UnitState, Candidate, CandidateLocations, Score)
            && TraceCandidateAction(UnitState, "evac_placement", Candidate, INDEX_NONE, Score)
            && Score > BestScore)
        {
            TargetIndex = Candidate.AvailableTargets.Length == 0 ? INDEX_NONE : 0;
            if (CanUseAction(UnitState, Candidate, TargetIndex))
            {
                BestAction = Candidate;
                BestTargetIndex = TargetIndex;
                BestScore = Score;
                BestUnit = UnitState;
                BestLocations = CandidateLocations;
                bMove = false;
                bArea = false;
                bHavePlan = true;
            bSelectedRoute = false;
            }
        }
        CandidateLocations.Length = 0;
        bGrenadeCandidate = false;
        if (UseExplosiveGrenades && AreaPlanner != none)
        {
            bGrenadeCandidate = AreaPlanner.ChooseAction(UnitState, Candidate, TargetIndex,
                CandidateLocations, CandidateAim, Score, AreaExits, MissionRecorder);
            if (MissionRecorder != none)
                MissionRecorder.Marker("grenade_scan", "unit=" $ UnitState.ObjectID
                    @ AreaPlanner.GetDiagnosticSummary());
        }
        if (bGrenadeCandidate && CanUseAreaPlan(UnitState, Candidate)
            && TraceCandidateAction(UnitState, "grenade", Candidate, TargetIndex, Score)
            && Score > BestScore && CanUseAction(UnitState, Candidate, TargetIndex))
        {
            BestAction = Candidate;
            BestTargetIndex = TargetIndex;
            BestScore = Score;
            BestUnit = UnitState;
            BestLocations = CandidateLocations;
            BestAim = CandidateAim;
            bMove = false;
            bArea = true;
            bHavePlan = true;
            bSelectedRoute = false;
        }
        // Share the comparison, but keep the reaction veto independent from explosive permissions.
        if (AreaPlanner == none && UnitState.FindAbility('KillZone').ObjectID > 0)
            AreaPlanner = new(self) class'APX_AreaAttackPlanner';
        for (AreaIndex = 0; AreaIndex < 3; ++AreaIndex)
        {
            if (AreaIndex == 0)
                AreaInput = 'KillZone';
            else if (AreaIndex == 1)
                AreaInput = 'RocketLauncher';
            else
                AreaInput = 'ShredderGun';
            if (AreaPlanner == none || (AreaIndex == 0 && !bSquadOverwatchSafe)
                || (AreaIndex > 0 && !UseExplosiveGrenades) || UnitState.FindAbility(AreaInput).ObjectID <= 0)
                continue;
            if (!class'APX_WeaponArea'.static.Choose(AreaPlanner, UnitState, FocusHistoryIndex,
                DelayedThreatEnemies, Candidate, CandidateAim, CandidateLocations, Score, MissionRecorder, AreaInput)
                || !CanUseAreaPlan(UnitState, Candidate) || !TraceCandidateAction(UnitState, "combat", Candidate, 0, Score)
                || Score <= BestScore || !CanUseAction(UnitState, Candidate, 0))
                continue;
            BestAction = Candidate;
            BestTargetIndex = 0;
            BestScore = Score;
            BestUnit = UnitState;
            BestLocations = CandidateLocations;
            BestAim = CandidateAim;
            bMove = false;
            bArea = true;
            bHavePlan = true;
            bSelectedRoute = false;
        }
        CandidatePath.Length = 0;
        if (class'APX_MissionPlanner'.static.ChoosePoisonEscape(UnitState, CandidatePath, Score, MissionRecorder)
            && TraceCandidateMove(UnitState, CandidatePath, Score))
        {
            if (MissionRecorder != none)
            {
                if (PoisonExitOffers == 0 || Score > PoisonExitScore)
                {
                    PoisonExitUnitID = UnitState.ObjectID;
                    PoisonExitScore = Score;
                }
                ++PoisonExitOffers;
            }
            if (Score > BestScore && CanUseMove(UnitState, CandidatePath, true))
            {
                BestPath = CandidatePath;
                BestMovePlanner = "poison_escape";
                BestScore = Score;
                BestUnit = UnitState;
                bMove = true;
                bArea = false;
                BestLocations.Length = 0;
                bHavePlan = true;
                bSelectedRoute = false;
            }
        }
        if (ControlledGrenades == none && DelayedThreatEnemies.Length > 0)
        {
            ControlledGrenades = new(self) class'APX_ControlledGrenadeThreat';
            ControlledGrenades.Capture(UnitState, FocusHistoryIndex, DelayedThreatEnemies);
        }
        if (ControlledGrenades != none && ControlledGrenades.IsCurrent()
            && CompareControlledGrenadeMove(UnitState, ControlledGrenades, DelayedThreatEnemies, BestScore,
                ((!bMove && BestUnit == UnitState) ? BestAction.AbilityObjectRef.ObjectID : 0),
                RemainingConcealmentChecks, RemainingTempoCoverChecks, CandidatePath, Score, ExplosionSnapshot))
        {
            BestPath = CandidatePath;
            BestMovePlanner = "controlled_grenade_disperse";
            BestScore = Score;
            BestUnit = UnitState;
            bMove = true;
            bArea = false;
            BestLocations.Length = 0;
            bHavePlan = true;
            bSelectedRoute = false;
        }
        if (CivilianMargin >= 0 && BestScore < 107.0
            && (CivilianMargin != 0 || class'APX_SquadPlanner'.static.IsLocalSoldier(UnitState, PlayerRef.ObjectID)))
        {
            if (class'APX_MissionPlanner'.static.ChooseCivilianMove(UnitState, RescueCivilians,
                CivilianMargin, FocusHistoryIndex, CivilianProbes, RemainingConcealmentChecks,
                RemainingTempoCoverChecks, CandidatePath, Score, CivilianCandidateID, CivilianCandidateKind, CivilianOption.Tried,
                ExplosionSnapshot, CivilianDelay) && CanUseMove(UnitState, CandidatePath))
            {
                Score = ScoreDetonationMove(UnitState, CandidatePath, Score, CivilianMargin <= 1);
                if (Score > CivilianApproachScore)
                {
                    CivilianApproachScore = Score;
                    CivilianApproachID = CivilianCandidateID;
                    CivilianApproachKind = CivilianCandidateKind;
                }
                CivilianOffer = PreferCivilianOffer(UnitState, CandidatePath, CivilianCandidateID, CivilianMargin,
                    FocusHistoryIndex, Score, bHavePlan && !bMove && !bArea && BestUnit == UnitState,
                    CivilianMedicalComparisons, CivilianMedicalChecks, CivilianMedicalEvidence,
                    BestAction, BestTargetIndex, BestScore);
                if (CivilianOffer > 0)
                {
                    bMove = CivilianOffer == 1;
                    if (bMove)
                    {
                        BestPath = CandidatePath;
                        BestMovePlanner = "civilian_rescue";
                        if (CivilianMargin == 0 && CivilianCandidateKind == "progress")
                            BestMovePlanner = "civilian_progress";
                    }
                    BestUnit = UnitState;
                    bArea = false;
                    BestLocations.Length = 0;
                    bHavePlan = true;
                    bSelectedRoute = false;
                }
                if (`XCOMHISTORY.GetCurrentHistoryIndex() != FocusHistoryIndex)
                {
                    UntilDecision = FMax(0.25, DecisionInterval);
                    return;
                }
            }
            else if (CivilianMargin <= 1 && CivilianOption.Tried.Length > 0 && CivilianOptions.Length < 6)
            {
                CivilianOption.Soldier = UnitState;
                QueueCivilianRetry(CivilianOptions, CivilianOption, CivilianMargin, RescueCivilianTiles);
            }
        }
        if (ChooseCompetitiveReposition(UnitState, BestScore,
            CandidatePath, Score, RemainingTempoCoverChecks, ExplosionSnapshot))
        {
            BestPath = CandidatePath;
            BestMovePlanner = "offensive_reposition";
            BestScore = Score;
            BestUnit = UnitState;
            bMove = true;
            bArea = false;
            BestLocations.Length = 0;
            bHavePlan = true;
            bSelectedRoute = false;
        }
        CandidatePath.Length = 0;
        // BestAction remains intact if this ordinary movement wins. Preserve
        // its original score only for this unit and this ranking step.
        LastShotScore = 0.0;
        if (bVisibleThreats && bHavePlan && !bMove && !bArea && BestUnit == UnitState)
            LastShotScore = BestScore;
        iCandidateRoutine = 0;
        iCandidateFirstBlue = 0;
        iCandidateEmergencyRoute = 0;
        DeferredBudgetPrefix.Length = 0;
        DeferredBudgetScore = 0.0;
        CandidateContactEvidence = "";
        DeferredContactEvidence = "";
        TileMap = none;
        MissionMoveDiagnostic = "reason=not_evaluated";
        MissionMoveOutcome = "not_proposed";
        if (bContactSearch && !class'APX_MissionPlanner'.static.ShouldEvacuate(UnitState))
        {
            MissionMovePlanner = "contact_search";
            // Active remembered contact keeps bCombatThreats true, so it
            // cannot produce the no-constructive-action stop traced below.
            bCandidateMove = ChooseContactSearchMove(UnitState, CandidatePath, Score,
                ContactSnapshotUnits, bContactSnapshotComplete, bSearchPressure, FocusHistoryIndex,
                RemainingRoutineContactChecks, RemainingContactTiles, RemainingContactLOS, CandidateContactEvidence,
                ExplosionSnapshot, RemainingTempoCoverChecks);
        }
        else
        {
            MissionMovePlanner = "mission";
            // Read only. Preserve rescue, scripted objectives, active ambushes
            // and escapes. One fresh cache per mover, never shared across turns.
            if (class'APX_FullIntel'.default.EnableFullIntel && !bPatrolActive
                && !PatrolAmbushPlanner.HasActiveStaging() && !bAnyReadyObjective
                && !bSquadUrgentHealAvailable && CivilianMargin < 0 && !HasAmbushStationaryHazard(UnitState)
                && !class'APX_MissionPlanner'.static.HasActiveMissionDeadline()
                && !class'APX_MissionPlanner'.static.ShouldEvacuate(UnitState)
                && !class'APX_MissionPlanner'.static.HasBleedingSquadmate(UnitState))
            {
                TileMap = new class'APX_ContactEnvelope';
                TileMap.BeginFields(UnitState, ContactSnapshotUnits, bContactSnapshotComplete, FocusHistoryIndex);
            }
            // Active patrol preparation retains the original shared pair budget
            // and streaming assessor, including work already spent this decision.
            if (bPatrolActive)
                RoutineContactAllowance = RemainingContactDetectors;
            else
                RoutineContactAllowance = RemainingRoutineContactChecks;
            // Keep a share for each later acting soldier. Unused local
            // allowance flows forward. Reserve up to eight tiles for the final
            // shorter path and partner checks. Patrols keep the full pool.
            RoutineTileAllowance = RemainingContactTiles;
            if (!bPatrolActive && !bVisibleThreats && !bContactSearch)
                RoutineTileAllowance = class'APX_ContactEnvelope'.static.RoutineContactTileShare(
                    Max(0, RemainingContactTiles - ContactTileReserve), RoutineUnitsRemaining + 1);
            RoutineTilesBefore = RoutineTileAllowance;
            RoutineBlockedEndpoints.Length = 0;
            if (!bPatrolActive && !bVisibleThreats && !bContactSearch)
                CollectRoutineBlockedEndpoints(UnitState.ObjectID, RoutineBlockedEndpoints);
            bCandidateMove = class'APX_MissionPlanner'.static.ChooseMove(
                UnitState, CandidatePath, Score, RemainingConcealmentChecks,
                RemainingCoverChecks, FocusTargetID, bFocusedGoal,
                RangedTargetID, bRangedFocusGoal,
                ContactSnapshotUnits, ContactSnapshotInteractives,
                bContactSnapshotComplete, ContactSnapshotReason,
                RoutineContactAllowance, RoutineTileAllowance, RemainingContactLOS,
                RouteTempo, PlayerState.PlayerTurnCount,
                PatrolAmbushPlanner.HasActiveStaging(), bContactSearch || bVisibleThreats,
                CandidateRouteGoal, iCandidateRoutine, iCandidateFirstBlue,
                RemainingTempoCoverChecks, iCandidateEmergencyRoute, MissionMoveDiagnostic,
                bPatrolActive, DeferredBudgetPrefix, DeferredBudgetScore,
                CandidateContactEvidence, DeferredContactEvidence, RoutineBlockedEndpoints,
                UnitPreparationRank, UnitPreparationStage, UnitPreparationScore,
                BudgetPreparationUnit == none && PreContactUnit == none
                    && !bPreContactPoisonPrepared && !bCombatThreats && !bPatrolActive
                    && !bSquadUrgentHealAvailable && !bAnyReadyObjective && !bSquadReloadPriorityVeto,
                UnitBudgetPreparationPath, UnitBudgetPreparationScore, UnitBudgetPreparationGoal,
                ExplosionSnapshot, BudgetPreparationObservation, FailedSweepGoal, FailedSweepReason, RepeatRisk, PullView, PairOpening, TileMap);
            if (PullView != none && MissionRecorder != none)
            {
                PullEvidence = PullView.MovementEvidence(UnitState, CandidatePath, bCandidateMove);
                if (PullEvidence != "")
                    MissionRecorder.Marker("pull_geometry", PullEvidence);
            }
            if (MissionRecorder != none && InStr(MissionMoveDiagnostic, " wounded_compare=") != INDEX_NONE)
                MissionRecorder.Marker("wounded_move_comparison", MissionMoveDiagnostic);
            if (MissionRecorder != none && InStr(MissionMoveDiagnostic, " support_line=") != INDEX_NONE)
                MissionRecorder.Marker("support_line", MissionMoveDiagnostic);
            // Observation of a position cost precedes the final squad choice.
            if (MissionRecorder != none && InStr(MissionMoveDiagnostic, " blast_origin_risk=") != INDEX_NONE)
                MissionRecorder.Marker("blast_origin", MissionMoveDiagnostic);
            // Keep each eligible actor's own marker and failed pursuit for this decision.
            if (!bCandidateMove && FailedSweepGoal.Length == 1)
                RememberSweepOption(SweepOptions, UnitState, FailedSweepGoal[0], CandidateRouteGoal, FailedSweepReason);
            // Keep the winning actor's own failed query, even when another
            // soldier's different goal owns the separate before-stop retry.
            if (!bCandidateMove && FailedSweepGoal.Length == 1 && FailedSweepReason == "sweep_native_path_unavailable"
                && BestUnit == UnitState && !bMove && !bArea && MeaningfulActionsThisTurn > 0
                && !bCombatThreats && !bPatrolActive && !PatrolAmbushPlanner.HasActiveStaging())
            {
                RepeatSweep.Soldier = UnitState;
                RepeatSweep.FailedGoal = FailedSweepGoal[0];
                RepeatSweep.MarkerGoal = CandidateRouteGoal;
            }
            // One saved path for the entire decision. Never compete with it
            // until the final ordinary opener and MayPrepare are established.
            if (BudgetPreparationUnit == none && UnitBudgetPreparationPath.Length > 1)
            {
                BudgetPreparationUnit = UnitState;
                BudgetPreparationPath = UnitBudgetPreparationPath;
                BudgetPreparationScore = UnitBudgetPreparationScore;
                BudgetPreparationGoal = UnitBudgetPreparationGoal;
            }
            if (!bPreContactPoisonPrepared && !bCombatThreats && !bPatrolActive)
                class'APX_PreContactPoison'.static.NotePreparationTrace(
                    SquadPreparationRank, SquadPreparationUnitID, SquadPreparationStage, SquadPreparationScore,
                    UnitPreparationRank, UnitState.ObjectID, UnitPreparationStage, UnitPreparationScore);
            RemainingContactTiles -= RoutineTilesBefore - RoutineTileAllowance;
            if (bPatrolActive)
                RemainingContactDetectors = RoutineContactAllowance;
            else
                RemainingRoutineContactChecks = RoutineContactAllowance;
        }
        if (bCandidateMove && iCandidateRoutine > 0 && iCandidateEmergencyRoute == 0
            && !bCombatThreats && !bPatrolActive && !PatrolAmbushPlanner.HasActiveStaging()
            && bContactSnapshotComplete && CivilianMargin < 0 && !bSquadUrgentHealAvailable
            && !bAnyReadyObjective && !bPreContactPoisonPrepared)
        {
            RoutineTilesBefore = RoutineTileAllowance;
            Score = ScoreRoutineContact(UnitState, CandidatePath, Score, ContactSnapshotUnits,
                FocusHistoryIndex, ExplosionSnapshot, RemainingContactLOS, CandidateContactEvidence,
                RemainingRoutineContactChecks, RoutineTileAllowance, RoutineUnitsRemaining, Approach);
            RemainingContactTiles -= RoutineTilesBefore - RoutineTileAllowance;
            if (Score > 2.0 && TileMap != none && Approach != none
                && !class'APX_MissionPlanner'.static.HasActiveMissionDeadline())
            {
                // Refresh the field for this exact path before reading the union.
                RoutinePositionChoice = TileMap.PlanningBand(CandidatePath);
                if (Approach.Matches(UnitState.ObjectID, CandidatePath))
                    Score = class'APX_ContactApproach'.static.OpeningFieldScore(Score, RoutinePositionChoice);
                if (TileMap.MultipleEntry())
                    Approach.Observe(UnitState.ObjectID, CandidatePath, 4);
                Score = TileMap.TeamEntryValue(Score, CandidatePath);
                if (UnitOverwatchPosition.UnitID == UnitState.ObjectID
                    && (Approach.NeedsFormation(UnitState.ObjectID, RoutinePositionChoice, MeaningfulActionsThisTurn)
                        || (Approach.StageOpening(UnitState.ObjectID, TileMap.MultipleEntry(),
                            RevealedOpeningSlot(CandidateContactEvidence))
                            && CanDelayEntry(PlayerRef.ObjectID, PlayerState.PlayerTurnCount)))
                    && Score > FormationArm.MoveScore)
                {
                    FormationArm = UnitOverwatchPosition;
                    FormationArm.Path = CandidatePath;
                    FormationArm.MoveScore = Score;
                }
                if (MissionRecorder != none)
                    MissionRecorder.Marker("opening_rank", "unit=" $ UnitState.ObjectID @ "adjusted=" $ Score);
            }
            if (Score == -10000.0)
                bCandidateMove = false;
        }
        if (bCandidateMove && TileMap == none && MissionRecorder != none && CandidatePath.Length >= 2)
            MissionRecorder.Marker("tile_contact_skip", SkippedField(UnitState, CandidatePath, MissionMovePlanner,
                FocusHistoryIndex, bPatrolActive || PatrolAmbushPlanner.HasActiveStaging(),
                bAnyReadyObjective || bSquadUrgentHealAvailable || CivilianMargin >= 0));
        bPenalizedMissionMove = false;
        if (bCandidateMove)
        {
            if (TileMap != none && MissionRecorder != none)
                MissionRecorder.Marker("tile_contact", TileMap.DescribeFields(CandidatePath)
                    @ "route=" $ class'APX_MissionRecorder'.static.RouteTiles(CandidatePath));
            if (bVisibleThreats && bContactSnapshotComplete && MissionMovePlanner == "mission"
                && iCandidateEmergencyRoute == 0 && !bPatrolActive && !HasAmbushStationaryHazard(UnitState))
            {
                Score = class'APX_ContactEnvelope'.static.ScoreSecondContact(UnitState, CandidatePath, Score,
                    CivilianMargin >= 0 || bAnyReadyObjective || bSquadUrgentHealAvailable
                    || class'APX_MissionPlanner'.static.HasActiveMissionDeadline()
                    || class'APX_MissionPlanner'.static.ShouldEvacuate(UnitState)
                    || class'APX_MissionPlanner'.static.HasBleedingSquadmate(UnitState),
                    ContactSnapshotUnits, DelayedThreatEnemies, MeleeObservedUnits, FocusHistoryIndex,
                    RemainingRoutineContactChecks, RemainingContactTiles, RemainingContactLOS, SecondContactDetail);
                if (SecondContactDetail != "" && MissionRecorder != none)
                    MissionRecorder.Marker("second_contact", SecondContactDetail);
            }
            UnadjustedMissionMoveScore = Score;
            Score = ScoreDetonationMove(UnitState, CandidatePath, Score, iCandidateEmergencyRoute > 0);
            bPenalizedMissionMove = Score < UnadjustedMissionMoveScore;
            DeferredBudgetScore = ScoreDetonationMove(UnitState, DeferredBudgetPrefix, DeferredBudgetScore);
        }
        // Resolve only the conditional paid partial premium against this
        // soldier's own qualified ordinary blue, regardless of current BestScore.
        // Every other native action already participated in the ordinary ranking.
        if (iConditionalPaidReload > 0)
        {
            if (HasQualifiedReloadBlue(UnitState, bCandidateMove, MissionMovePlanner,
                CandidatePath, Score, iCandidateRoutine, iCandidateEmergencyRoute,
                DeferredBudgetPrefix, DeferredBudgetScore))
            {
                PendingCombatAction = OrdinaryCombatAction;
                PendingCombatTarget = OrdinaryCombatTarget;
                PendingCombatScore = OrdinaryCombatScore;
            }
            if (PendingCombatScore > -1000.0)
            {
                PendingCombatScore = class'APX_MissionPlanner'.static.ApplyConstructiveSoftPenalty(
                    PendingCombatScore, class'APX_SquadPlanner'.static.UnsupportedOpeningPenaltyForAction(
                        UnitState, PendingCombatAction, PendingCombatTarget));
                if (TraceCandidateAction(UnitState, "combat", PendingCombatAction, PendingCombatTarget,
                    PendingCombatScore, TargetReview)
                    && WinsDelayedCombatComparison(PendingCombatScore, BestScore,
                        CombatEntryBestScore, BestUnit == UnitState)
                    && CanUseAction(UnitState, PendingCombatAction, PendingCombatTarget))
                {
                    BestAction = PendingCombatAction;
                    BestTargetIndex = PendingCombatTarget;
                    BestScore = PendingCombatScore;
                    BestUnit = UnitState;
                    if (TargetReview != none)
                        TargetReview.BindWinner(BestUnit, BestAction, BestTargetIndex, BestScore);
                    bMove = false;
                    bArea = false;
                    BestLocations.Length = 0;
                    bHavePlan = true;
                    bSelectedRoute = false;
                }
            }
        }
        // Keep the two best already-qualified blue routes. The second can only
        // compete in the final preparation check, without another search.
        if (bCandidateMove && MissionMovePlanner == "mission" && !bPreContactPoisonPrepared
            && !bCombatThreats && !bPatrolActive && iCandidateRoutine > 0
            && Score > 2.0 && (AlternatePreContactUnit == none || Score > AlternatePreContactScore)
            && class'APX_PreContactPoison'.static.IsClearPreparationEvidence(
                CandidateContactEvidence, iCandidateFirstBlue, iCandidateEmergencyRoute))
        {
            if (CanUseMove(UnitState, CandidatePath))
            {
                if (PreContactUnit == none || Score > PreContactScore)
                {
                    if (PreContactUnit != none)
                    {
                        AlternatePreContactUnit = PreContactUnit;
                        AlternatePreContactPath = PreContactPath;
                        AlternatePreContactScore = PreContactScore;
                        AlternatePreContactGoal = PreContactGoal;
                        AlternatePreContactEvidence = PreContactEvidence;
                    }
                    PreContactUnit = UnitState;
                    PreContactPath = CandidatePath;
                    PreContactScore = Score;
                    PreContactGoal = CandidateRouteGoal;
                    PreContactEvidence = CandidateContactEvidence;
                }
                else
                {
                    AlternatePreContactUnit = UnitState;
                    AlternatePreContactPath = CandidatePath;
                    AlternatePreContactScore = Score;
                    AlternatePreContactGoal = CandidateRouteGoal;
                    AlternatePreContactEvidence = CandidateContactEvidence;
                }
            }
            else if (PreContactUnit == none || Score > PreContactScore)
                class'APX_PreContactPoison'.static.NotePreparationTrace(
                    SquadPreparationRank, SquadPreparationUnitID, SquadPreparationStage, SquadPreparationScore,
                    4, UnitState.ObjectID, "controller_endpoint_rejected", Score);
        }
        if (bCandidateMove && bHavePlan && !bMove && !bArea && BestUnit == UnitState
            && bCombatThreats && MissionMovePlanner == "mission" && !bPenalizedMissionMove
            && iCandidateRoutine == 0 && iCandidateEmergencyRoute == 0 && !bPatrolActive
            && !bAnyReadyObjective && !bSquadUrgentHealAvailable && CivilianMargin < 0)
            Score += RetreatBeforeBlast(PullView, ExplosionSnapshot, UnitState, BestAction, BestTargetIndex, CandidatePath);
        // Compare both destinations before choosing a combat move. An
        // unsupported forecast cannot produce a reward for escaping it.
        if (bCandidateMove && bCombatThreats && ControlledGrenades != none
            && MissionMovePlanner == "mission" && !bAnyReadyObjective && CivilianMargin < 0
            && !bSquadUrgentHealAvailable && iCandidateEmergencyRoute == 0)
        {
            Score -= ControlledGrenades.MovePenalty(UnitState, CandidatePath);
            if (DeferredBudgetPrefix.Length > 1)
                DeferredBudgetScore -= ControlledGrenades.MovePenalty(UnitState, DeferredBudgetPrefix);
        }
        if (bCandidateMove
            && TraceCandidateMove(UnitState, CandidatePath, Score)
            && Score > BestScore && CanUseMove(UnitState, CandidatePath,
                iCandidateEmergencyRoute > 0))
            bMissionMoveAccepted = true;
        else
            bMissionMoveAccepted = false;

        // A retained native prefix can replace an otherwise legal main path
        // when the endpoint penalty made it worse. Keep both hard gates.
        if (bCandidateMove && DeferredBudgetPrefix.Length > 1
            && (!bMissionMoveAccepted || (bPenalizedMissionMove && DeferredBudgetScore > Score))
            && DeferredBudgetScore > BestScore
            && TraceCandidateMove(UnitState, DeferredBudgetPrefix, DeferredBudgetScore)
            && CanUseMove(UnitState, DeferredBudgetPrefix))
        {
            CandidatePath = DeferredBudgetPrefix;
            Score = DeferredBudgetScore;
            iCandidateRoutine = 1;
            iCandidateFirstBlue = 0;
            iCandidateEmergencyRoute = 0;
            bMissionMoveAccepted = true;
            CandidateContactEvidence = DeferredContactEvidence;
        }
        if (bMissionMoveAccepted)
        {
            // The routine flag excludes immediate combat. Retain the actual non-emergency winner instead.
            MobilityUnitID = 0;
            if (MissionMovePlanner == "mission" && iCandidateEmergencyRoute == 0 && !bPenalizedMissionMove
                && CandidatePath.Length > 1)
            {
                MobilityUnitID = UnitState.ObjectID;
                MobilityDestination = CandidatePath[CandidatePath.Length - 1];
            }
            BestPath = CandidatePath;
            BestMovePlanner = MissionMovePlanner;
            BestMissionContactEvidence = CandidateContactEvidence;
            MissionMoveOutcome = "selected";
            BestScore = Score;
            BestUnit = UnitState;
            bMove = true;
            bArea = false;
            BestLocations.Length = 0;
            bHavePlan = true;
            bSelectedRoute = !bContactSearch && iCandidateRoutine > 0;
            bSelectedFirstBlue = bSelectedRoute && iCandidateFirstBlue > 0;
            BestRouteGoal = CandidateRouteGoal;
            SelectedRouteDestination = CandidatePath[CandidatePath.Length - 1];
            SelectedRouteUnitID = UnitState.ObjectID;
        }

        // Trace the already evaluated candidate, not another native query.
        if (MissionMoveOutcome != "selected" && bCandidateMove)
        {
            if (Score <= BestScore)
                MissionMoveOutcome = "outscored";
            else
                MissionMoveOutcome = "controller_rejected";
        }
        // The optional pair comparison yields space to the final order.
        // Keep the ordinary stop summary deferred until a real no-plan stop.
        if (MissionRecorder != none)
        {
            if (bCandidateMove && InStr(MissionMoveDiagnostic, " repeat_impact=") != INDEX_NONE)
                MissionRecorder.QueueRoutineOverwatchMarker("repeat_grenade",
                    "unit=" $ UnitState.ObjectID @ "comparison=" $ MissionMoveOutcome
                    @ "best_here=" $ BestScore @ MissionMoveDiagnostic);
            if (MoveStopDiagnostics.Length < 16)
                MoveStopDiagnostics.AddItem("unit=" $ UnitState.ObjectID
                    @ "ap=" $ UnitState.NumActionPoints()
                    @ "branch=" $ MissionMovePlanner @ "outcome=" $ MissionMoveOutcome
                    @ MissionMoveDiagnostic);
            else
                ++MoveStopOmitted;
        }

        // Save only the pair that owns the current winning order. No
        // new path search and no displacement of a different actor's order.
        if (UnitBindReload != none && bHavePlan && !bArea && BestUnit == UnitState
            && (bMissionMoveAccepted || (!bMove
                && BestAction.AbilityObjectRef.ObjectID == UnitBindReload.ReloadAction.AbilityObjectRef.ObjectID)))
        {
            BindReload = UnitBindReload;
            if (bCandidateMove && MissionMovePlanner == "mission" && iCandidateRoutine == 0
                && iCandidateEmergencyRoute == 0 && !bPenalizedMissionMove && Score > 2.0
                && CandidatePath.Length <= 32 && DeferredBudgetPrefix.Length == 0)
            {
                BindReload.Path = CandidatePath;
                BindReload.MoveScore = Score;
                BindReload.RouteEvidence = CandidateContactEvidence;
            }
        }

        // A missing path is also evidence. Keep one shot and at most
        // one ordinary route, even when the path or AP gate rejects it.
        if (LastSoldier == none && bVisibleThreats && LastShotScore > 2.0
            && class'APX_LastSoldier'.static.IsShotCandidate(UnitState, BestAction, BestTargetIndex, DelayedThreatEnemies)
            && class'APX_LastSoldier'.static.IsAlone(UnitState))
        {
            LastSoldier = new(self) class'APX_LastSoldier';
            LastSoldier.ExposureView = PullView;
            LastSoldier.ExplosionSnapshot = ExplosionSnapshot;
            LastSoldier.UnitID = UnitState.ObjectID;
            LastSoldier.TargetID = BestAction.AvailableTargets[BestTargetIndex].PrimaryTarget.ObjectID;
            LastSoldier.ShotID = BestAction.AbilityObjectRef.ObjectID;
            LastSoldier.ShotIndex = BestTargetIndex;
            LastSoldier.ShotScoreBefore = LastShotScore;
            if (UnitShots != none)
                UnitShots.BindToStrike(LastSoldier, FocusHistoryIndex);
            LastSoldier.bMoveWon = bMissionMoveAccepted;
            if (bRangedFocusGoal)
                LastSoldier.FocusID = RangedTargetID;
            LastSoldier.RouteStatus = LastSoldier.ClassifyRoute(bCandidateMove,
                MissionMovePlanner == "mission" && iCandidateRoutine == 0 && iCandidateEmergencyRoute == 0
                && !bPenalizedMissionMove && Score > 2.0 && !bPatrolActive, MissionMoveDiagnostic);
            if (LastSoldier.RouteStatus == "proposed")
            {
                LastSoldier.MoveScore = Score;
                LastSoldier.RouteStatus = "controller_rejected";
                if (CandidatePath.Length > 1 && CandidatePath.Length <= 32 && CanUseMove(UnitState, CandidatePath))
                {
                    LastSoldier.RouteStatus = "qualified";
                    LastSoldier.Path = CandidatePath;
                    LastSoldier.RouteEvidence = CandidateContactEvidence;
                }
            }
        }

        // Retain a losing combat movement proposal for the same recipient.
        if (AidTiming != none && bCandidateMove && MissionMovePlanner == "mission"
            && iCandidateRoutine == 0 && iCandidateEmergencyRoute == 0 && !bPenalizedMissionMove
            && !bPatrolActive && CanUseMove(UnitState, CandidatePath))
        {
            AidTiming.RememberMove(UnitState, CandidatePath, Score, CandidateContactEvidence);
            if (AreaExits != none && Score <= 2.0)
                AreaExits.NoteRoute(UnitState, CandidatePath, Score, "");
        }
        else if (AreaExits != none)
        {
            if (!bCandidateMove)
                AreaExits.NoteRoute(UnitState, CandidatePath, Score, "no_candidate");
            else if (MissionMovePlanner != "mission" || iCandidateRoutine != 0 || iCandidateEmergencyRoute != 0)
                AreaExits.NoteRoute(UnitState, CandidatePath, Score, "not_ordinary");
            else if (bPenalizedMissionMove || bPatrolActive)
                AreaExits.NoteRoute(UnitState, CandidatePath, Score, "hazard_or_patrol");
            else
                AreaExits.NoteRoute(UnitState, CandidatePath, Score, "controller_rejected");
        }

        // Capture the route only for this native arm order. The final choice
        // uses the pair only when one of the two still wins the squad ranking.
        if (UnitOverwatchPosition.UnitID > 0 && bCandidateMove && MissionMovePlanner == "mission"
            && iCandidateRoutine > 0 && iCandidateEmergencyRoute == 0 && !bPenalizedMissionMove
            && InStr(CandidateContactEvidence, "status=0 reason=clear_current_snapshot_only ") == 0
            && (bMissionMoveAccepted || (iCandidateFirstBlue > 0 && BestUnit == UnitState && !bMove && !bArea
                && BestAction.AbilityObjectRef.ObjectID == UnitOverwatchPosition.ArmAction.AbilityObjectRef.ObjectID)))
        {
            UnitOverwatchPosition.Path = CandidatePath;
            UnitOverwatchPosition.RouteGoal = CandidateRouteGoal;
            UnitOverwatchPosition.RouteEvidence = CandidateContactEvidence;
            UnitOverwatchPosition.MoveScore = Score;
            OverwatchPosition = UnitOverwatchPosition;
        }

        // Offer X4 progress independently of a search for remembered contacts.
        bCompareTimedObjective = ShouldCompareTimedObjective(
            FocusBattle != none
                && FocusBattle.MapData.ActiveMission.sType == "SabotageTransmitter",
            FocusBattle != none
                && class'APX_PlantInteractionKnowledge'.static.NativePlantObjectivePhase(
                    FocusBattle) == 0,
            TimedNativeTimer, UnitState.GetMyTemplateName() == 'BerserkerMP');
        if (bCompareTimedObjective && (bContactSearch || UnitState.NumActionPoints() == 1))
        {
            bTimedMoveFound = class'APX_MissionPlanner'.static.ChooseTimedBerserkerObjective(
                UnitState, FocusBattle, TimedNativeTimer, CandidatePath, Score, TimedMoveReason,
                RemainingConcealmentChecks, RemainingTempoCoverChecks, ExplosionSnapshot);
            if (MissionRecorder != none)
                MissionRecorder.Marker("timed_objective_comparison",
                    "unit=" $ UnitState.ObjectID
                    @ "turn=" $ PlayerState.PlayerTurnCount
                    @ "timer=" $ TimedNativeTimer
                    @ "ap=" $ UnitState.NumActionPoints()
                    @ "recent_contact=" $ string(bContactSearch)
                    @ "found=" $ string(bTimedMoveFound)
                    @ "reason=" $ TimedMoveReason
                    @ "candidate_score=" $ Score
                    @ "best_before=" $ BestScore);
            if (bTimedMoveFound && TraceCandidateMove(UnitState, CandidatePath, Score)
                && Score > BestScore && CanUseMove(UnitState, CandidatePath))
            {
                BestPath = CandidatePath;
                BestMovePlanner = UnitState.NumActionPoints() == 1
                    ? "timed_last_ap_objective" : "timed_mission_route";
                BestScore = Score;
                BestUnit = UnitState;
                bMove = true;
                bArea = false;
                BestLocations.Length = 0;
                bHavePlan = true;
                bSelectedRoute = false;
                bSelectedFirstBlue = false;
            }
        }
        CandidatePath.Length = 0;
        bRescueMove = class'APX_MissionPlanner'.static.ChooseRescueMove(UnitState, CandidatePath, Score, RescuePatientID);
        if (MissionRecorder != none && class'APX_MissionPlanner'.static.HasBleedingSquadmate(UnitState))
            class'APX_MedicalApproach'.static.RecordRescueWindow(MissionRecorder, UnitState, RescuePatientID);
        if (bRescueMove && TraceCandidateMove(UnitState, CandidatePath, Score)
            && Score > BestScore && CanUseMove(UnitState, CandidatePath, RescuePatientID > 0))
        {
            BestPath = CandidatePath;
            BestMovePlanner = "rescue";
            BestScore = Score;
            BestUnit = UnitState;
            bMove = true;
            bArea = false;
            BestLocations.Length = 0;
            bHavePlan = true;
            bSelectedRoute = false;
            if (MissionRecorder != none)
                MissionRecorder.Marker("rescue_candidate", "unit=" $ UnitState.ObjectID
                    @ "patient=" $ RescuePatientID @ "score=" $ Score);
        }
        // #28: MEDICAL (nonbleeding) approach is not stabilization and never
        // fabricates a legal heal target. Only the actually submitted blue
        // move is dispatched; next decision re-reads native ability cache.
        CandidatePath.Length = 0;
        if (class'APX_MedicalApproach'.static.CanProposeApproach(
                bSquadUrgentHealAvailable, RemainingMedicalSamples)
            && class'APX_MissionPlanner'.static.ChooseMedicalMove(
                UnitState, CandidatePath, Score, MedicalPatientID,
                RemainingCoverChecks, RemainingConcealmentChecks, RemainingMedicalSamples, ExplosionSnapshot)
            && RankDetonationMove(UnitState, CandidatePath, Score)
            && Score > BestScore
            && CanUseMove(UnitState, CandidatePath, MedicalPatientID > 0))
        {
            BestPath = CandidatePath;
            BestMovePlanner = "medical_approach";
            BestScore = Score;
            BestUnit = UnitState;
            bMove = true;
            bArea = false;
            BestLocations.Length = 0;
            bHavePlan = true;
            bSelectedRoute = false;
            if (MissionRecorder != none)
                MissionRecorder.Marker("medical_approach_candidate",
                    "unit=" $ UnitState.ObjectID
                    @ "patient=" $ MedicalPatientID
                    @ "score=" $ Score
                    @ "kind=heal_or_native_detox"
                    @ "activation=next_decision_native_cache_required");
        }
        // Patrol anticipation is a bounded candidate, not a forced order.
        // Rescue/urgent timers and actual combat stay higher priority.
        PatrolApproachPath.Length = 0;
        if (bPatrolActive && !bCombatThreats
            && BestScore < 80.0
            && FocusBattle != none
            && FocusBattle.MapData.ActiveMission.sType != "SabotageTransmitter"
            && !class'APX_MissionPlanner'.static.HasActiveMissionDeadline()
            && !class'APX_MissionPlanner'.static.HasBleedingSquadmate(UnitState)
            && !class'APX_MissionPlanner'.static.ShouldEvacuate(UnitState)
            && PatrolAmbushPlanner.ChooseApproach(UnitState,
                ContactSnapshotUnits, ContactSnapshotInteractives,
                bContactSnapshotComplete, ContactSnapshotReason,
                RemainingContactDetectors, RemainingContactTiles,
                RemainingContactLOS, PatrolApproachPath, PatrolApproachScore,
                PatrolApproachReason, RemainingConcealmentChecks, RemainingCoverChecks, ExplosionSnapshot)
            && PatrolApproachScore > BestScore + 6.0
            && RankDetonationMove(UnitState, PatrolApproachPath, PatrolApproachScore)
            && (BestScore <= 2.0 || PatrolApproachScore > BestScore + 6.0)
            && CanUseMove(UnitState, PatrolApproachPath))
        {
            BestPath = PatrolApproachPath;
            BestMovePlanner = "patrol_approach";
            BestScore = PatrolApproachScore;
            BestUnit = UnitState;
            bMove = true;
            bArea = false;
            BestLocations.Length = 0;
            bHavePlan = true;
            bSelectedRoute = false;
            bSelectedPatrolMove = true;
            PatrolApproachUnitID = UnitState.ObjectID;
            PatrolApproachDestination = PatrolApproachPath[PatrolApproachPath.Length - 1];
            if (MissionRecorder != none)
                MissionRecorder.Marker("patrol_ambush_approach",
                    "unit=" $ UnitState.ObjectID
                    @ "group=" $ PatrolAmbushPlanner.CurrentGroupID()
                    @ "score=" $ PatrolApproachScore
                    @ "reason=" $ PatrolApproachReason);
        }
        CandidatePath.Length = 0;
        if (!bCombatThreats
            && class'APX_MissionPlanner'.static.ChooseLootMove(
                UnitState, CandidatePath, Score, RemainingConcealmentChecks)
            && RankDetonationMove(UnitState, CandidatePath, Score)
            && Score > BestScore && CanUseMove(UnitState, CandidatePath))
        {
            BestPath = CandidatePath;
            BestMovePlanner = "loot";
            BestScore = Score;
            BestUnit = UnitState;
            bMove = true;
            bArea = false;
            BestLocations.Length = 0;
            bHavePlan = true;
            bSelectedRoute = false;
            if (MissionRecorder != none)
                MissionRecorder.Marker("loot_candidate", "unit=" $ UnitState.ObjectID @ "score=" $ Score);
        }
    }

    // Release the four reserved attempts once for the two smallest margins.
    if (CivilianMargin >= 0 && CivilianMargin <= 1)
    {
        CivilianProbes += CivilianReserve;
        CivilianProbesBefore = CivilianProbes;
        CivilianRetryChoice = "skipped";
        if (CivilianApproachID > 0)
            CivilianRetryReason = "ordinary_available";
        else if (BestScore >= 107.0 || bAnyReadyObjective || bSquadUrgentHealAvailable
            || (bMove && (BestMovePlanner == "rescue" || BestMovePlanner == "medical_approach")))
            CivilianRetryReason = "priority";
        else
        {
            if (FindCivilianAlternative(CivilianOptions, RescueCivilians, CivilianMargin, FocusHistoryIndex, PlayerRef.ObjectID,
                CivilianProbes, RemainingConcealmentChecks, RemainingTempoCoverChecks, CivilianRescuer,
                CandidatePath, Score, CivilianCandidateID, CivilianRetryReason, ExplosionSnapshot, CivilianDelay))
            {
                CivilianApproachScore = Score;
                CivilianApproachID = CivilianCandidateID;
                CivilianApproachKind = CivilianRetryReason;
                CivilianRetryChoice = "kept_plan";
                CivilianOffer = PreferCivilianOffer(CivilianRescuer, CandidatePath, CivilianCandidateID, CivilianMargin,
                    FocusHistoryIndex, Score, bHavePlan && !bMove && !bArea && BestUnit == CivilianRescuer,
                    CivilianMedicalComparisons, CivilianMedicalChecks, CivilianMedicalEvidence,
                    BestAction, BestTargetIndex, BestScore);
                if (CivilianOffer > 0)
                {
                    bMove = CivilianOffer == 1;
                    CivilianRetryChoice = "heal";
                    if (bMove)
                    {
                        CivilianRetryChoice = "move";
                        BestPath = CandidatePath;
                        BestMovePlanner = "civilian_progress";
                        if (CivilianRetryReason == "ring")
                            BestMovePlanner = "civilian_rescue";
                    }
                    BestUnit = CivilianRescuer;
                    bArea = false;
                    BestLocations.Length = 0;
                    bHavePlan = true;
                    bSelectedRoute = false;
                    bSelectedFirstBlue = false;
                    bSelectedPatrolMove = false;
                    BestMissionContactEvidence = "";
                }
            }
            else if (CivilianProbesBefore > CivilianProbes)
                CivilianRetryChoice = "rejected";
            if (!IsCurrentAidDecision(FocusHistoryIndex)
                || !CurrentFireDecision(FocusHistoryIndex, PlayerRef.ObjectID))
            {
                UntilDecision = FMax(0.25, DecisionInterval);
                return;
            }
        }
        CivilianEvidence = CivilianEvidence @ "approach_kind=" $ CivilianApproachKind
            @ "alternate_probes=" $ (CivilianProbesBefore - CivilianProbes)
            @ "alternate_reason=" $ CivilianRetryReason @ "alternate_choice=" $ CivilianRetryChoice
            @ "ordinary_probes=" $ (28 - CivilianProbesBefore) @ "reserved_probes=" $ CivilianReserve
            @ "probe_history=" $ FocusHistoryIndex @ "probe_player=" $ PlayerRef.ObjectID
            @ "cover_left=" $ RemainingTempoCoverChecks @ "concealment_left=" $ RemainingConcealmentChecks;
    }

    // Retain the same frame and native counter for the early rescue window.
    if (CivilianMargin > 1 && MissionRecorder != none)
        CivilianEvidence = CivilianEvidence @ "approach_kind=" $ CivilianApproachKind
            @ "alternate_probes=0 alternate_reason=early_window alternate_choice=skipped"
            @ "ordinary_probes=" $ (24 - CivilianProbes) @ "reserved_probes=0"
            @ "probe_history=" $ FocusHistoryIndex @ "probe_player=" $ PlayerRef.ObjectID
            @ "cover_left=" $ RemainingTempoCoverChecks @ "concealment_left=" $ RemainingConcealmentChecks;

    // Explore only when the whole squad lacks an objective, attack or useful
    // mission move. Sampling the player's fog never queries hidden enemies.
    if (ExploreUnseenMap && !class'APX_FullIntel'.default.EnableFullIntel
        && ExplorationPlanner != none && !bCombatThreats
        && (!bHavePlan || BestScore < 15.0))
    {
        foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', UnitState)
        {
            if (UnitState.GetAssociatedPlayerID() != PlayerRef.ObjectID
                || UnitState.GetTeam() != eTeam_XCom || !UnitState.IsAbleToAct()
                || UnitState.IsCivilian() || UnitState.GetMyTemplate().bIsCosmetic
                || !class'APX_ExplorationPlanner'.static.CanExplore(UnitState))
                continue;
            bCanExplore = true;
            CandidatePath.Length = 0;
            if (ExplorationPlanner.ChooseMove(
                UnitState, CandidatePath, Score, RemainingConcealmentChecks,
                RouteTempo, PlayerState.PlayerTurnCount, CandidateRouteGoal)
                && RankDetonationMove(UnitState, CandidatePath, Score)
                && Score > BestScore && CanUseMove(UnitState, CandidatePath))
            {
                BestPath = CandidatePath;
                BestMovePlanner = "exploration";
                BestScore = Score;
                BestUnit = UnitState;
                BestLocations.Length = 0;
                bMove = true;
                bArea = false;
                bHavePlan = true;
                bSelectedRoute = true;
                bSelectedFirstBlue = false;
                BestRouteGoal = CandidateRouteGoal;
                SelectedRouteDestination = CandidatePath[CandidatePath.Length - 1];
                SelectedRouteUnitID = UnitState.ObjectID;
            }
        }
        if (bCanExplore && (!bHavePlan || BestScore <= 2.0)
            && ExplorationPlanner.HasPendingSearch())
        {
            Status = StatusWaiting;
            return;
        }
    }

    // A choice is local to this decision. The next frame rescans legal
    // actions and current bind evidence, even when reload wins this pair.
    if (BindReload != none && bHavePlan && !bArea && BestUnit != none && BestUnit.ObjectID == BindReload.UnitID
        && ((bMove && BestMovePlanner == "mission")
            || (!bMove && BestAction.AbilityObjectRef.ObjectID == BindReload.ReloadAction.AbilityObjectRef.ObjectID)))
    {
        BindChoice = CompareBindReload(BindReload, BestUnit, FocusHistoryIndex, DelayedThreatEnemies,
            bAnyReadyObjective || bSquadUrgentHealAvailable || CivilianMargin >= 0
            || bPatrolActive || PatrolAmbushPlanner.HasActiveStaging()
            || bFocusedGoal || bNativeStrikeOnly);
        if (!IsCurrentAidDecision(FocusHistoryIndex))
            return;
        if (BindChoice == 1 && bMove)
        {
            BestAction = BindReload.ReloadAction;
            BestTargetIndex = BindReload.ReloadIndex;
            BestScore = BindReload.ReloadScore;
            BestPath.Length = 0;
            BestMovePlanner = "";
            BestMissionContactEvidence = "";
            bMove = false;
        }
        if (BindChoice == 2 && !bMove)
        {
            BestPath = BindReload.Path;
            BestMovePlanner = "mission";
            BestScore = BindReload.MoveScore;
            BestMissionContactEvidence = BindReload.RouteEvidence;
            bMove = true;
            bSelectedRoute = false;
            bSelectedFirstBlue = false;
            BestLocations.Length = 0;
        }
    }

    // Compare the same unit's original pair only. A later winning
    // order, another move planner or a stale history cannot be displaced.
    if (LastSoldier != none && bHavePlan && !bArea && BestUnit != none
        && BestUnit.ObjectID == LastSoldier.UnitID && bMove == LastSoldier.bMoveWon
        && BestAction.AbilityObjectRef.ObjectID == LastSoldier.ShotID && BestTargetIndex == LastSoldier.ShotIndex
        && (!bMove || BestMovePlanner == "mission"))
    {
        if (ChooseLastSoldierMove(LastSoldier, BestUnit, BestAction, BestTargetIndex,
            LastSoldier.ShotScoreBefore, FocusHistoryIndex, DelayedThreatEnemies,
            bAnyReadyObjective || bSquadUrgentHealAvailable || CivilianMargin >= 0
                || bPatrolActive || PatrolAmbushPlanner.HasActiveStaging()
                || bFocusedGoal || bNativeStrikeOnly))
        {
            BestPath = LastSoldier.Path;
            BestMovePlanner = "mission";
            BestScore = LastSoldier.MoveScore;
            BestMissionContactEvidence = LastSoldier.RouteEvidence;
            bMove = true;
            bSelectedRoute = false;
            bSelectedFirstBlue = false;
            BestLocations.Length = 0;
        }
        else if (LastSoldier.bStandingChosen)
        {
            BestAction = LastSoldier.StandingAction;
            BestTargetIndex = LastSoldier.StandingShotIndex;
            BestScore = LastSoldier.StandingScore;
            BestPath.Length = 0;
            BestMovePlanner = "";
            BestMissionContactEvidence = "";
            bMove = false;
            bSelectedRoute = false;
            bSelectedFirstBlue = false;
        }
        else if (LastSoldier.bReloadFirst)
        {
            // Only the current self action. Any movement requires a new decision.
            BestAction = LastSoldier.ReloadAction;
            BestTargetIndex = LastSoldier.ReloadIndex;
            BestScore = class'APX_CombatPlanner'.static.ScoreEmptyReload(true, false);
            BestPath.Length = 0;
            BestMovePlanner = "";
            BestMissionContactEvidence = "";
            bMove = false;
            bSelectedRoute = false;
            bSelectedFirstBlue = false;
        }
        else if (LastSoldier.bRestoreShot)
        {
            BestPath.Length = 0;
            BestMovePlanner = "";
            BestScore = LastSoldier.ShotScoreBefore;
            BestMissionContactEvidence = "";
            bMove = false;
        }
        if (LastSoldier.bStaleMelee || LastSoldier.PullGate == "incomplete" || !IsCurrentAidDecision(FocusHistoryIndex))
            return;
    }

    // A blocked center can change the order of ordinary combat actions.
    // No target or automatic throw is carried into the next decision.
    if (AreaExits != none && AreaExits.Count() > 0)
    {
        if (!bHavePlan || bArea || bMove || BestUnit == none)
            AreaExits.Gate = "no_eligible_order";
        else if (bAnyReadyObjective || bPatrolActive || PatrolAmbushPlanner.HasActiveStaging()
            || bSquadUrgentHealAvailable || CivilianMargin >= 0 || bNativeStrikeOnly)
            AreaExits.Gate = "squad_priority";
        else
            AreaExits.Gate = AreaDeferralGate(BestUnit, BestAction, BestTargetIndex, FocusHistoryIndex);
        if (AreaExits.Gate == ""
            && ApplyAreaExit(AreaExits, AidTiming, FocusHistoryIndex, DelayedThreatEnemies,
                ExplosionSnapshot, RemainingConcealmentChecks, RemainingTempoCoverChecks,
                BestUnit, BestScore, BestPath))
        {
            bMove = true;
            BestMovePlanner = "area_exit";
            bSelectedRoute = false;
            bSelectedFirstBlue = false;
            BestLocations.Length = 0;
        }
    }
    if (MissionRecorder != none && AreaExits != none && AreaExits.GateEvidence() != "")
        MissionRecorder.QueueRoutineOverwatchMarker("area_exit_gate", AreaExits.GateEvidence());

    // Compare after all actors have contributed, before the final emergency check.
    if (AidTiming != none && bHavePlan && !bArea && !bMove && BestUnit != none
        && !bAnyReadyObjective && !bPatrolActive && !PatrolAmbushPlanner.HasActiveStaging()
        && ApplyAidTiming(AidTiming, FocusHistoryIndex, DelayedThreatEnemies,
            BestUnit, BestAction, BestTargetIndex, BestScore, BestPath, BestMissionContactEvidence))
    {
        bMove = true;
        BestMovePlanner = "mission";
        bSelectedRoute = false;
        bSelectedFirstBlue = false;
        BestLocations.Length = 0;
    }

    // A movement or firearm winner never enters ApplyAidTiming's cast comparison.
    if (PairOpening != none && bHavePlan && !bArea && BestUnit != none)
    {
        if (PairOpening.Evaluate(bAnyReadyObjective || bSquadUrgentHealAvailable || CivilianMargin >= 0
            || bPatrolActive || PatrolAmbushPlanner.HasActiveStaging() || bFocusedGoal || bNativeStrikeOnly
            || bSelectedRoute || DetonationDecisionHistory != INDEX_NONE || BindChoice > 0,
            DelayedThreatEnemies, BestUnit, BestAction, BestTargetIndex, BestScore, bMove, BestMovePlanner, BestPath))
        {
            BestUnit = PairOpening.SelectedUnit;
            BestAction = PairOpening.SelectedAction;
            BestTargetIndex = PairOpening.SelectedSlot;
            BestScore = PairOpening.SelectedScore;
            BestLocations.Length = 0;
            BestPath.Length = 0;
            BestMovePlanner = "";
            BestMissionContactEvidence = "";
            bMove = false;
            bSelectedFirstBlue = false;
            if (TargetReview != none)
                TargetReview.BindWinner(BestUnit, BestAction, BestTargetIndex, BestScore);
        }
        if (MissionRecorder != none)
        {
            PairDetail = PairOpening.Describe();
            if (PairDetail != "")
                MissionRecorder.QueueRoutineOverwatchMarker("pair_opening", PairDetail);
        }
    }
    if (AidTiming != none && !IsCurrentAidDecision(FocusHistoryIndex))
        return;

    // Measure possible loss of squad concealment before an attack. The
    // conditional observation does not grant targets or certify activation.
    if (bHavePlan && !bMove && BestUnit != none && BestUnit.IsConcealed())
    {
        RevealMap = class'APX_SquadPlanner'.static.ReviewReveal(BestUnit, BestAction, BestTargetIndex,
            ContactSnapshotUnits, bContactSnapshotComplete, FocusHistoryIndex);
        if (RevealMap != none && MissionRecorder != none)
            MissionRecorder.Marker("squad_reveal", RevealMap.DescribeReveal());
    }

    // A concealed offensive order uses one preparation decision. The patrol
    // arm-only path still serves orders outside this concealed coordinator.
    if (CoordinateConcealedAmbush && bHavePlan && !bMove && !bArea && BestUnit != none)
    {
        Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(BestAction.AbilityObjectRef.ObjectID));
        bCoordinateOpening = Ability != none && Ability.GetMyTemplate() != none
            && Ability.GetMyTemplate().Hostility == eHostility_Offensive
            && class'APX_SquadPlanner'.static.SquadIsConcealed(PlayerRef.ObjectID);
    }

    // No reaction is prearmed without an actual native legal single-target
    // ranged opener NOW. Pre-contact variants never manufacture targets.
    if (!bCoordinateOpening && bSquadOverwatchSafe && bPatrolActive && bHavePlan && !bMove && !bArea
        && BestUnit != none
        && PatrolAmbushPlanner.ChooseReactionSupport(PlayerRef.ObjectID,
            BestUnit, BestAction, BestTargetIndex, BestScore,
            PatrolSupporter, PatrolReaction, PatrolReactionIndex,
            PatrolReactionScore, RemainingContactLOS)
        && CanUseAction(PatrolSupporter, PatrolReaction, PatrolReactionIndex))
    {
        if (MissionRecorder != none)
            MissionRecorder.Marker("patrol_ambush_arm",
                "group=" $ PatrolAmbushPlanner.CurrentGroupID()
                @ "opener=" $ BestUnit.ObjectID
                @ "supporter=" $ PatrolSupporter.ObjectID
                @ "phase=" $ string(PatrolAmbushPlanner.CurrentPhase()));
        BestUnit = PatrolSupporter;
        BestAction = PatrolReaction;
        BestTargetIndex = PatrolReactionIndex;
        BestScore = PatrolReactionScore;
        BestLocations.Length = 0;
        bMove = false;
        bArea = false;
        bSelectedPatrolReaction = true;
        PatrolReactionUnitID = PatrolSupporter.ObjectID;
        PatrolReactionAbilityID = PatrolReaction.AbilityObjectRef.ObjectID;
        bSelectedPatrolMove = false;
    }

    // Keep the native opener unless exactly one action improves participation.
    if (bCoordinateOpening)
    {
        AmbushOpenReason = AmbushOpeningReason(BestUnit, bContactSnapshotComplete,
            bSquadUrgentHealAvailable, bAnyReadyObjective, CivilianMargin);
        AmbushOutcome = "opening";
        AmbushReactionLimit = INDEX_NONE;
        if (bPatrolActive)
            AmbushReactionLimit = Clamp(PatrolAmbushPlanner.MaxReactionSupport, 1, 3);
        if (class'APX_SquadPlanner'.static.ChoosePreparation(PlayerRef.ObjectID, BestUnit,
            AmbushUnit, AmbushAction, AmbushTargetIndex, AmbushPath, AmbushScore,
            bSquadOverwatchSafe && (!bPatrolActive || PatrolAmbushPlanner.OpeningReactionSlots() > 0),
            RemainingConcealmentChecks, BestAction, BestTargetIndex,
            AmbushOpenReason, AmbushReactionLimit, RemainingContactLOS, AmbushReadiness, RevealMap)
            && ((AmbushPath.Length > 1 && CanUseMove(AmbushUnit, AmbushPath)
                    && AllowsDetonationPreparation(AmbushUnit, AmbushPath, none, BestPath))
                || (AmbushPath.Length == 0 && !HasAmbushStationaryHazard(AmbushUnit)
                    && CanUseAction(AmbushUnit, AmbushAction, AmbushTargetIndex))))
        {
            if (MissionRecorder != none)
                MissionRecorder.Marker("ambush_setup", "opener=" $ BestUnit.ObjectID
                    @ "unit=" $ AmbushUnit.ObjectID @ "move=" $ string(AmbushPath.Length > 1));
            BestUnit = AmbushUnit;
            BestAction = AmbushAction;
            BestTargetIndex = AmbushTargetIndex;
            BestPath = AmbushPath;
            BestMovePlanner = "ambush_preparation";
            BestScore = AmbushScore;
            BestLocations.Length = 0;
            bSelectedRoute = false; // Planner superseded route candidate.
            bMove = AmbushPath.Length > 1;
            bArea = false;
            ++AmbushPreparationActions;
            if (bPatrolActive && !bMove)
            {
                bSelectedPatrolReaction = true;
                PatrolReactionUnitID = AmbushUnit.ObjectID;
                PatrolReactionAbilityID = AmbushAction.AbilityObjectRef.ObjectID;
            }
            AmbushOutcome = "correction";
            RoutineOverwatch.ExcludeFromStreak();
        }
        else if (MissionRecorder != none)
            MissionRecorder.Marker("ambush_opening", "unit=" $ BestUnit.ObjectID
                @ "preparations=" $ AmbushPreparationActions);
        if (MissionRecorder != none)
            MissionRecorder.QueueRoutineOverwatchMarker("ambush_readiness",
                AmbushReadiness @ "selection=" $ AmbushOutcome);
    }

    // Evaluate the fallback once, after the whole squad's ordinary plans and
    // opener preparation. A score from the fallback cannot mask a later plan.
    if (FocusBattle != none && ShouldSearchSabotageRecovery(BestScore,
            FocusBattle.MapData.ActiveMission.sType == "SabotageCC")
        && SelectSquadSabotageRecovery(PC.m_XGPlayer, BestUnit, BestPath, BestScore,
            ContactSnapshotUnits, ContactSnapshotInteractives, bContactSnapshotComplete,
            ContactSnapshotReason, RemainingContactDetectors, RemainingContactTiles,
            RemainingContactLOS, RemainingCoverChecks, RemainingConcealmentChecks,
            RemainingTempoCoverChecks, ExplosionSnapshot))
    {
        BestMovePlanner = "objective_recovery";
        bMove = true;
        bArea = false;
        BestLocations.Length = 0;
        bHavePlan = true;
        bSelectedRoute = false;
        bSelectedPatrolMove = false;
        bSelectedPatrolReaction = false;
    }

    if (bContactSnapshotComplete && PatrolAmbushPlanner.CurrentPhase() == 'none'
        && IsRoutineOverwatchContext(bCombatThreats, bPatrolActive,
            PatrolAmbushPlanner.HasActiveStaging(), AmbushPreparationActions, bSquadOverwatchSafe)
        && !bAnyReadyObjective && !bSquadUrgentHealAvailable
        && CivilianMargin < 0 && bHavePlan && !bArea && BestUnit != none
        && OverwatchPosition.UnitID == BestUnit.ObjectID
        && ((!bMove && BestAction.AbilityObjectRef.ObjectID == OverwatchPosition.ArmAction.AbilityObjectRef.ObjectID)
            || (bMove && bSelectedRoute && BestMovePlanner == "mission"
                && !bPreContactChoice && BestMissionContactEvidence == OverwatchPosition.RouteEvidence
                && BestPath.Length == OverwatchPosition.Path.Length
                && BestPath[BestPath.Length - 1] == OverwatchPosition.Path[OverwatchPosition.Path.Length - 1])))
    {
        RoutinePositionChoice = EvaluateRoutineOverwatchPosition(BestUnit, OverwatchPosition, FocusHistoryIndex,
            AmbushPatrolRef.ObjectID, ContactSnapshotUnits, RemainingRoutineContactChecks,
            RemainingContactLOS, RoutinePositionEvidence);
        if (RoutinePositionChoice > 0)
        {
            BestPath = OverwatchPosition.Path;
            BestMovePlanner = "mission";
            BestScore = FMax(3.0, OverwatchPosition.MoveScore);
            BestMissionContactEvidence = OverwatchPosition.RouteEvidence;
            BestRouteGoal = OverwatchPosition.RouteGoal;
            SelectedRouteUnitID = BestUnit.ObjectID;
            SelectedRouteDestination = BestPath[BestPath.Length - 1];
            bMove = true;
            bSelectedRoute = true;
            bSelectedFirstBlue = false; // Reserve the following AP for the arm order.
        }
        else if (RoutinePositionChoice < 0 && bMove
            && (RoutinePositionHoldPlayerID != PlayerRef.ObjectID
                || RoutinePositionHoldTurn < PlayerState.PlayerTurnCount - 1
                || RoutinePositionHoldTurn > PlayerState.PlayerTurnCount))
        {
            BestAction = OverwatchPosition.ArmAction;
            BestTargetIndex = OverwatchPosition.TargetIndex;
            BestPath.Length = 0;
            BestScore = 3.0;
            bMove = false;
            bSelectedRoute = false;
            bSelectedFirstBlue = false;
            bRoutineOverwatchHold = true;
        }
        if (MissionRecorder != none)
            MissionRecorder.QueueRoutineOverwatchMarker("routine_overwatch_position",
                "unit=" $ BestUnit.ObjectID @ "history=" $ FocusHistoryIndex
                @ "preference=" $ RoutinePositionChoice @ "move_in_comparison=" $ string(bMove) @ RoutinePositionEvidence);
    }

    // Report the first observed local skip once, even when no retry is attempted.
    if (MissionRecorder != none && BudgetPreparationObservation != "")
        MissionRecorder.Marker("aoe_retry_capture", BudgetPreparationObservation);

    // A real search route has already competed with every ordinary order.
    // Revisit a legal last-round refill only after a verified unused arm.
    if (bContactSearch && bHavePlan && !bArea && BestUnit != none && RoutineOverwatch != none
        && ((!bMove && BestScore <= 5.0) || (bMove && BestMovePlanner == "contact_search"))
        && bContactSnapshotComplete && bSquadOverwatchSafe && !bAnyReadyObjective
        && !bSquadUrgentHealAvailable && CivilianMargin < 0 && !bSearchPressure
        && !bPatrolActive && !PatrolAmbushPlanner.HasActiveStaging() && !PatrolAmbushPlanner.CanWaitForContact()
        && !bRoutineOverwatchHold && !bSelectedPatrolReaction && AmbushPreparationActions == 0
        && `XWORLD != none)
    {
        SearchWorld = `XWORLD;
        SearchRebuilds = SearchWorld.NumRebuilds;
        bPreferRefill = CompareSearchRefill(BestUnit, BestAction, bMove, BestScore,
            PlayerState.PlayerTurnCount, FocusHistoryIndex, ContactSnapshotUnits,
            RemainingRoutineContactChecks, RemainingContactLOS, SearchReview);
        if (!IsCurrentAidDecision(FocusHistoryIndex) || SearchWorld != `XWORLD
            || SearchWorld.NumRebuilds != SearchRebuilds)
            return;
        if (MissionRecorder != none && SearchReview.Prior != -2)
            MissionRecorder.QueueRoutineOverwatchMarker("search_overwatch",
                DescribeSearchRefill(BestUnit, PlayerState.PlayerTurnCount, bMove, BestScore, SearchReview));
        if (bPreferRefill)
        {
            BestAction = SearchReview.ReloadAction;
            BestTargetIndex = SearchReview.ReloadIndex;
            BestScore = SearchReview.Value;
            BestPath.Length = 0;
            BestLocations.Length = 0;
            BestMissionContactEvidence = "";
            BestMovePlanner = "";
            bMove = false;
            bSelectedRoute = false;
            bSelectedFirstBlue = false;
        }
    }

    // A failed mission advance does not exhaust nearby lines of sight. Preserve
    // real staging and let the existing pre-contact and hazard gates run next.
    if (bHavePlan && !bMove && !bArea && BestUnit != none && BestScore <= 5.0
        && bContactSnapshotComplete && bSquadOverwatchSafe && !bAnyReadyObjective
        && !bSquadUrgentHealAvailable && CivilianMargin < 0 && !bRoutineOverwatchHold
        && !bSelectedPatrolReaction && AmbushPreparationActions == 0
        && !PatrolAmbushPlanner.CanWaitForContact())
    {
        if (CompareRepeatOverwatch(BestUnit, BestAction, BestTargetIndex, PlayerState.PlayerTurnCount,
            FocusHistoryIndex, bCombatThreats, ContactSnapshotUnits, ContactSnapshotInteractives,
            ExplosionSnapshot, RemainingRoutineContactChecks, RemainingContactTiles, RemainingContactLOS,
            RemainingTempoCoverChecks, RemainingConcealmentChecks, CandidatePath, CandidateContactEvidence,
            RepeatSweep, BestScore, RepeatGain, ComparedRepeatArmID))
        {
            BestPath = CandidatePath;
            BestMovePlanner = "mission";
            BestMissionContactEvidence = CandidateContactEvidence;
            BestScore = FMax(3.0, BestScore + 1.0);
            BestLocations.Length = 0;
            bMove = true;
            bSelectedRoute = RepeatGain > 0.0;
            if (bSelectedRoute)
            {
                // Remember only the accepted endpoint. Never issue a second-blue ticket.
                BestScore = RepeatGain;
                BestRouteGoal = RepeatSweep.MarkerGoal;
                SelectedRouteUnitID = BestUnit.ObjectID;
                SelectedRouteDestination = BestPath[BestPath.Length - 1];
            }
            bSelectedFirstBlue = false;
            bSelectedPatrolMove = false;
            bPreContactChoice = false;
        }
        // A manual stop or replaced native frame also invalidates the old arm.
        if (!bEnabled || `XCOMHISTORY != DetonationCaptureHistory
            || `XCOMHISTORY.GetCurrentHistoryIndex() != FocusHistoryIndex
            || `XCOMHISTORY.GetGameStateFromHistory(FocusHistoryIndex) != DetonationCaptureFrame)
            return;
    }

    // Compare just the retained legal blue against the final ordinary opener.
    // Other planners and the native action competition have already won or lost.
    // Keep diagnostic evidence in the existing chosen result, not a new entry.
    if (bHavePlan && bMove && BestUnit != none && BestMovePlanner == "mission" && BestPath.Length > 1
        && class'APX_PreContactPoison'.static.IsContactOpeningEvidence(BestMissionContactEvidence))
    {
        PreContactReason = "context_not_qualified";
        ShortPreparationGate = "context_not_qualified";
        ShortWeaponEvidence = "";
        ShortPreparationEndpoints = INDEX_NONE;
        PreContactRetryStage = "";
        // Freeze the retry allowance before assessment can consume it.
        PreContactRetryTilesBefore = RemainingContactTiles;
        PreContactRetrySteps = 0;
        if (class'APX_PreContactPoison'.static.MayPrepare(bPreContactPoisonPrepared,
            bCombatThreats, bPatrolActive || PatrolAmbushPlanner.HasActiveStaging(),
            bSquadUrgentHealAvailable || bAnyReadyObjective
                || class'APX_MissionPlanner'.static.HasActiveMissionDeadline()
                || class'APX_MissionPlanner'.static.HasBleedingSquadmate(BestUnit)
                || class'APX_MissionPlanner'.static.ShouldEvacuate(BestUnit),
            bContactSnapshotComplete, BestMovePlanner, BestMissionContactEvidence))
        {
            PreContactReason = "no_clear_blue_alternative";
            PreContactRetryStage = "not_retained";
            ShortPreparationGate = "existing_preparation";
            if (PreContactUnit == none)
                ShortPreparationGate = "reload_priority";
            // Give one targeted partner move the retry slot before spending
            // its remaining shared budget. A generic retained path can still
            // use the slot if the short search produces no qualified path.
            if (PreContactUnit == none && !bSquadReloadPriorityVeto)
            {
                ShortPreparationSteps = Min(8, Min(RemainingContactTiles, RemainingTempoCoverChecks));
                ShortPreparationSteps = Min(ShortPreparationSteps, RemainingRoutineContactChecks
                    / Max(1, ContactSnapshotUnits.Length + ContactSnapshotInteractives.Length));
                ShortPreparationGate = "search_budget";
                if (ShortPreparationSteps > 0
                    && class'APX_ContactEnvelope'.static.HasRoutinePairBudget(1,
                        ContactSnapshotUnits.Length + ContactSnapshotInteractives.Length, RemainingRoutineContactChecks)
                    && class'APX_PreContactPoison'.static.FindShortPreparation(BestUnit,
                        ContactSnapshotUnits, FocusHistoryIndex, ShortPreparationSteps, RouteTempo, PlayerState.PlayerTurnCount,
                        RemainingContactLOS, RemainingConcealmentChecks, ShortPreparationPartner, UnitBudgetPreparationPath,
                        UnitBudgetPreparationScore, UnitBudgetPreparationGoal, ShortPreparationShooter,
                        BestPath[BestPath.Length - 1], ExplosionSnapshot,
                        ShortPreparationGate, ShortPreparationEndpoints, ShortPreparationApproach, ShortWeaponEvidence))
                {
                    if (CanUseMove(ShortPreparationPartner, UnitBudgetPreparationPath))
                    {
                        BudgetPreparationUnit = ShortPreparationPartner;
                        BudgetPreparationPath = UnitBudgetPreparationPath;
                        BudgetPreparationScore = UnitBudgetPreparationScore;
                        BudgetPreparationGoal = UnitBudgetPreparationGoal;
                    }
                    else
                    {
                        ShortPreparationShooter = 0;
                        ShortPreparationGate = "visit_policy";
                    }
                }
                else
                    ShortPreparationShooter = 0;
            }
            if (BudgetPreparationUnit != none)
            {
                PreContactRetrySteps = BudgetPreparationPath.Length - 1;
                PreContactRetryStage = "not_attempted";
            }
            // Complete one zero-work, locally skipped blue only from the
            // pool left after all ordinary and recovery candidates. No change
            // to their allocation, scores or choices on a failed proof.
            if (PreContactUnit == none && BudgetPreparationUnit != none
                && !bSquadReloadPriorityVeto && BudgetPreparationScore > 2.0
                && CanUseMove(BudgetPreparationUnit, BudgetPreparationPath))
            {
                if (class'APX_MissionPlanner'.static.TryFinishBudgetPreparation(
                    BudgetPreparationUnit, BudgetPreparationPath, ContactSnapshotUnits,
                    ContactSnapshotInteractives, bContactSnapshotComplete, ContactSnapshotReason,
                    FocusHistoryIndex, RemainingRoutineContactChecks, RemainingContactTiles,
                    RemainingContactLOS, RemainingTempoCoverChecks, PreContactEvidence, PreContactRetryStage, ExplosionSnapshot))
                {
                    PreContactUnit = BudgetPreparationUnit;
                    PreContactPath = BudgetPreparationPath;
                    PreContactScore = BudgetPreparationScore;
                    PreContactGoal = BudgetPreparationGoal;
                }
            }
            if (PreContactUnit != none)
            {
                if (CanUseMove(PreContactUnit, PreContactPath))
                {
                    if (AlternatePreContactUnit != none
                        && !CanUseMove(AlternatePreContactUnit, AlternatePreContactPath))
                        AlternatePreContactUnit = none;
                    bShortPreparationCompared = ShortPreparationShooter > 0;
                    bPreContactChoice = class'APX_PreContactPoison'.static.ComparePreparation(
                        BestUnit, BestPath, BestScore, PreContactUnit, PreContactPath, PreContactScore,
                        ContactSnapshotUnits, FocusHistoryIndex, PreContactComparedScore, PreContactReason,
                        AlternatePreContactUnit, AlternatePreContactPath, AlternatePreContactScore,
                        RemainingContactLOS, iUseAlternatePreContact, ShortPreparationShooter,
                        bShortPreparationCompared && ShortPreparationApproach > 0);
                    if (bPreContactChoice && iUseAlternatePreContact > 0)
                    {
                        PreContactUnit = AlternatePreContactUnit;
                        PreContactPath = AlternatePreContactPath;
                        PreContactGoal = AlternatePreContactGoal;
                        PreContactEvidence = AlternatePreContactEvidence;
                    }
                    if (!bPreContactChoice)
                        class'APX_PreContactPoison'.static.NotePreparationTrace(
                            SquadPreparationRank, SquadPreparationUnitID, SquadPreparationStage, SquadPreparationScore,
                            4, PreContactUnit.ObjectID, "comparison_rejected", PreContactScore);
                }
                else
                    class'APX_PreContactPoison'.static.NotePreparationTrace(
                        SquadPreparationRank, SquadPreparationUnitID, SquadPreparationStage, SquadPreparationScore,
                        4, PreContactUnit.ObjectID, "controller_final_rejected", PreContactScore);
            }
            if (bPreContactChoice && !AllowsDetonationPreparation(PreContactUnit, PreContactPath, BestUnit, BestPath))
            {
                bPreContactChoice = false;
                PreContactReason = "detonation_risk_increase";
            }
            if (!bPreContactChoice)
                BestMissionContactEvidence = BestMissionContactEvidence
                    @ class'APX_PreContactPoison'.static.DescribePreparationTrace(
                        SquadPreparationRank, SquadPreparationUnitID, SquadPreparationStage, SquadPreparationScore);
            if (bPreContactChoice)
            {
                PreContactEvidence = PreContactEvidence @ "aoe_preparation=" $ PreContactReason
                    @ "opener_unit=" $ BestUnit.ObjectID;
                BestUnit = PreContactUnit;
                BestPath = PreContactPath;
                BestMovePlanner = "mission"; // Existing qualified mission path, with AoE evidence.
                BestScore = PreContactComparedScore;
                BestMissionContactEvidence = PreContactEvidence;
                bSelectedRoute = true;
                bSelectedFirstBlue = false; // Preserve the reserved AP; no second blue ticket.
                BestRouteGoal = PreContactGoal;
                SelectedRouteUnitID = BestUnit.ObjectID;
                SelectedRouteDestination = BestPath[BestPath.Length - 1];
                bSelectedPatrolMove = false;
                bSelectedPatrolReaction = false;
            }
        }
        if (!bPreContactChoice)
            BestMissionContactEvidence = BestMissionContactEvidence @ "aoe_preparation=" $ PreContactReason;
        // Attach the same retry observation to either of the competing moves.
        if (PreContactRetryStage != "")
            BestMissionContactEvidence = BestMissionContactEvidence
                @ "aoe_retry_stage=" $ PreContactRetryStage @ "aoe_retry_steps=" $ PreContactRetrySteps
                @ "aoe_retry_tiles_before=" $ PreContactRetryTilesBefore;
        if (ShortPreparationShooter > 0)
        {
            BestMissionContactEvidence = BestMissionContactEvidence
                @ "aoe_retry_source=short_partner short_partner_shooter=" $ ShortPreparationShooter;
            ShortPreparationGate = class'APX_PreContactPoison'.static.ShortPreparationOutcome(
                PreContactRetryStage, BudgetPreparationScore, bShortPreparationCompared,
                bPreContactChoice, iUseAlternatePreContact, PreContactReason);
        }
        BestMissionContactEvidence = BestMissionContactEvidence
            @ class'APX_PreContactPoison'.static.DescribeShortPreparation(
                ShortPreparationGate, ShortPreparationEndpoints);
        if (ShortPreparationApproach > 0)
            BestMissionContactEvidence = BestMissionContactEvidence @ "short_partner_scope=caster_move_estimate";
        if (ShortWeaponEvidence != "")
            BestMissionContactEvidence = BestMissionContactEvidence @ ShortWeaponEvidence;
    }

    // Final emergency comparison uses the normal native submission below.
    if (CompareDetonationExits(PlayerRef.ObjectID, FocusHistoryIndex, DelayedThreatEnemies, bMove,
        BestAction.AbilityObjectRef.ObjectID, BestUnit, BestPath, BestScore, RemainingConcealmentChecks,
        bMove && (BestMovePlanner == "rescue" || (BestMovePlanner == "civilian_rescue" && CivilianMargin <= 1)), ExplosionSnapshot))
    {
        bHavePlan = true;
        bMove = true;
        bArea = false;
        bSelectedRoute = false;
        bSelectedPatrolMove = false;
        bSelectedPatrolReaction = false;
        bPreContactChoice = false;
        BestMovePlanner = "detonation_escape";
    }

    // If native verification crossed a committed frame, replan instead of
    // spending AP on either the now-stale escape or the old ordinary order.
    if (DetonationDecisionHistory != INDEX_NONE
        && !IsCurrentDetonationDecision(FocusHistoryIndex))
    {
        UntilDecision = FMax(0.25, DecisionInterval);
        return;
    }

    // The global winner already beat staying and changing scouts. Try one
    // shorter blue only if the exact uncovered approach still won. Share
    // the existing one-preparation limit and never award a second blue.
    if (bHavePlan && bMove && bSelectedRoute && BestUnit != none && BestMovePlanner == "mission"
        && !bPreContactChoice && !bPreContactPoisonPrepared && !bCombatThreats
        && !bPatrolActive && !PatrolAmbushPlanner.HasActiveStaging() && DetonationDecisionHistory == INDEX_NONE
        && !bAnyReadyObjective && !bSquadUrgentHealAvailable && CivilianMargin < 0
        && Approach.Matches(BestUnit.ObjectID, BestPath) && RevealedOpeningSlot(BestMissionContactEvidence) > 0
        && class'APX_CivilianRescueKnowledge'.static.RescueObjectivePhase(FocusBattle) == 0
        && Approach.TryShort(self, BestUnit, BestPath, BestScore, BestRouteGoal, RouteTempo,
            PlayerState.PlayerTurnCount, ExplosionSnapshot, ContactSnapshotUnits, ContactSnapshotInteractives,
            bContactSnapshotComplete, ContactSnapshotReason, FocusHistoryIndex, RemainingRoutineContactChecks,
            RemainingContactTiles, RemainingContactLOS, RemainingTempoCoverChecks, RemainingConcealmentChecks))
    {
        BestPath = Approach.ShortPath;
        BestMovePlanner = "mission";
        BestScore = Approach.ShortScore;
        BestMissionContactEvidence = Approach.ShortEvidence @ "contact_approach=shorter";
        BestRouteGoal = Approach.ShortGoal;
        SelectedRouteDestination = BestPath[BestPath.Length - 1];
        bSelectedFirstBlue = false;
        bPreContactChoice = true;
    }

    // A single stationary support order may precede the selected contact route.
    // Emergency and safe pre-contact moves have already had their comparison.
    if (bHavePlan && bMove && BestUnit != none && BestMovePlanner == "mission"
        && bContactSnapshotComplete && !bPreContactChoice
        && bSquadOverwatchSafe && !bCombatThreats && !bPatrolActive && !PatrolAmbushPlanner.HasActiveStaging()
        && !bAnyReadyObjective && !bSquadUrgentHealAvailable
        && class'APX_CivilianRescueKnowledge'.static.RescueObjectivePhase(FocusBattle) == 0
        && !class'APX_MissionPlanner'.static.HasActiveMissionDeadline()
        && !class'APX_MissionPlanner'.static.HasBleedingSquadmate(BestUnit)
        && !class'APX_MissionPlanner'.static.ShouldEvacuate(BestUnit)
        && !HasAmbushStationaryHazard(BestUnit))
    {
        RevealedContactSlot = RevealedOpeningSlot(BestMissionContactEvidence);
        if (RevealedContactSlot > 0 && CanUseMove(BestUnit, BestPath))
        {
            ContactOpening = new(self) class'APX_SquadPlanner';
            bContactReactionSelected = ChooseRevealedContactReaction(BestUnit, ContactSnapshotUnits,
                RevealedContactSlot, FocusHistoryIndex, RemainingContactLOS, ContactOpening);
            if (MissionRecorder != none)
                MissionRecorder.QueueRoutineOverwatchMarker("revealed_contact_preparation",
                    ContactOpening.DescribeContact(BestUnit.ObjectID, BestPath[BestPath.Length - 1],
                        BestScore, bContactReactionSelected));
            if (bContactReactionSelected)
            {
                ContactOpening.GetContactOrder(AmbushUnit, AmbushAction, AmbushTargetIndex, ContactArmValue);
                BestUnit = AmbushUnit;
                BestAction = AmbushAction;
                BestTargetIndex = AmbushTargetIndex;
                BestScore = FMax(3.0, ContactArmValue);
                BestLocations.Length = 0;
                bMove = false;
                bArea = false;
                bSelectedRoute = false;
                bSelectedPatrolMove = false;
                bSelectedPatrolReaction = false;
                RoutineOverwatch.ExcludeFromStreak();
            }
        }
    }

    // First compare a different scout, shorter route and verified partner.
    // The fallback is an existing self-stance only. No turn is ended here.
    if (bHavePlan && bMove && bSelectedRoute && BestUnit != none && BestMovePlanner == "mission"
        && FormationArm.UnitID == BestUnit.ObjectID && class'APX_ContactApproach'.static.SameRoute(FormationArm.Path, BestPath)
        && !bPreContactChoice && !bPreContactPoisonPrepared && !bContactReactionSelected
        && ContactOpening != none && bSquadOverwatchSafe && !bCombatThreats
        && !bAnyReadyObjective && !bSquadUrgentHealAvailable && CivilianMargin < 0
        && !bPatrolActive && !PatrolAmbushPlanner.HasActiveStaging()
        && !class'APX_MissionPlanner'.static.HasActiveMissionDeadline()
        && !class'APX_MissionPlanner'.static.HasBleedingSquadmate(BestUnit)
        && !class'APX_MissionPlanner'.static.ShouldEvacuate(BestUnit)
        && !HasAmbushStationaryHazard(BestUnit) && Approach.CurrentMap()
        && CanUseAction(BestUnit, FormationArm.ArmAction, FormationArm.TargetIndex))
    {
        if (MeaningfulActionsThisTurn == 0)
            bEntryDelay = true;
        BestAction = FormationArm.ArmAction;
        BestTargetIndex = FormationArm.TargetIndex;
        BestScore = 3.0;
        BestLocations.Length = 0;
        bMove = false;
        bArea = false;
        bSelectedRoute = false;
        RoutineOverwatch.ExcludeFromStreak();
        if (MissionRecorder != none)
            MissionRecorder.Marker("formation_hold", "unit=" $ BestUnit.ObjectID @ "reason=unsupported_red_entry");
    }

    // One extra native long query, then at most six cached blue probes on two false results.
    if (SweepOptions.Length > 0 && !bCombatThreats && !bPatrolActive
        && !bAnyReadyObjective && !bSquadUrgentHealAvailable && CivilianMargin < 0
        && MeaningfulActionsThisTurn == 0 && (!bHavePlan || BestScore <= 2.0)
        && TrySweepAlternativeBeforeStop(SweepOptions, PlayerRef.ObjectID, FocusHistoryIndex,
            PlayerState.PlayerTurnCount,
            ContactSnapshotUnits, ContactSnapshotInteractives, bContactSnapshotComplete, ContactSnapshotReason,
            ExplosionSnapshot, RemainingRoutineContactChecks, RemainingContactTiles, RemainingContactLOS,
            RemainingTempoCoverChecks, RemainingConcealmentChecks, CandidatePath, Score, CandidateContactEvidence,
            SweepRecoveryUnit, SweepRecoveryMarker, SweepRiskActors))
    {
        BestUnit = SweepRecoveryUnit;
        BestPath = CandidatePath;
        BestMovePlanner = "mission";
        BestScore = Score;
        BestMissionContactEvidence = CandidateContactEvidence;
        BestLocations.Length = 0;
        BestRouteGoal = SweepRecoveryMarker;
        SelectedRouteUnitID = SweepRecoveryUnit.ObjectID;
        SelectedRouteDestination = BestPath[BestPath.Length - 1];
        bHavePlan = true;
        bMove = true;
        bArea = false;
        bSelectedRoute = true;
        bSelectedFirstBlue = false;
        bSelectedPatrolMove = false;
        bSelectedPatrolReaction = false;
        bPreContactChoice = false;
    }

    bRoutineOverwatchContext = IsRoutineOverwatchContext(bCombatThreats, bPatrolActive,
        PatrolAmbushPlanner.HasActiveStaging(), AmbushPreparationActions, bSquadOverwatchSafe);
    if (SweepOptions.Length > 0 && bRoutineOverwatchContext && bHavePlan && BestScore == 2.0
        && MeaningfulActionsThisTurn == 0 && !bMove && !bArea && BestUnit != none && BestLocations.Length == 0
        && bContactSnapshotComplete && !bAnyReadyObjective && !bSquadUrgentHealAvailable
        && CivilianMargin < 0 && !bSelectedPatrolReaction && !bCoordinateOpening)
    {
        if (SweepReserve != none)
            SweepReserve.PrepareWindow(SweepOptions[0].MarkerGoal, SweepOptions[0].FailedGoal, ContactSnapshotUnits);
        SweepReserveGate = SweepReserveReason(BestUnit, BestAction, BestTargetIndex, PlayerRef.ObjectID,
            PlayerState.PlayerTurnCount, FocusHistoryIndex, FocusBattle, ExplosionSnapshot, SweepRiskActors);
        bSweepReserve = SweepReserveGate == "unsafe_route";
        if (SweepReserveGate == "limit")
        {
            if (SweepReserve == none)
                SweepReserveGate = "limit limit_reason=missing";
            else
                SweepReserveGate = SweepReserveGate @ "limit_reason=" $ SweepReserve.LastGate;
        }
        if (MissionRecorder != none)
            MissionRecorder.QueueRoutineOverwatchMarker("sweep_reserve",
                "owner=" $ PlayerRef.ObjectID @ "turn=" $ PlayerState.PlayerTurnCount
                @ "history=" $ FocusHistoryIndex @ "unit=" $ BestUnit.ObjectID
                @ "arm=" $ BestAction.AbilityObjectRef.ObjectID @ "gate=" $ SweepReserveGate);
    }
    if (!bRoutineOverwatchContext)
        RoutineOverwatch.ExcludeFromStreak();
    else if (!bSweepReserve)
        RecordRoutineOverwatchDecision(PlayerState.PlayerTurnCount, bHavePlan, BestScore,
            MoveStopDiagnostics, MoveStopOmitted);

    // Describe the compared offers, independently of the later native receipt.
    if (MissionRecorder != none && CivilianDelay != none)
        CivilianEvidence = CivilianEvidence @ CivilianDelay.Describe(bHavePlan, bArea, bMove,
            BestMovePlanner, BestAction, BestTargetIndex, bAnyReadyObjective || bSquadUrgentHealAvailable);
    // Capture the comparison now. The optional marker yields its slot to the chosen order or stop.
    if (MissionRecorder != none && CivilianEvidence != "")
        MissionRecorder.QueueRoutineOverwatchMarker("civilian_choice", CivilianEvidence
            @ "eligible=" $ RescueCivilians.Length @ "last_hostile=" $ FinalCivilianThreatID
            @ "approach_target=" $ CivilianApproachID @ "approach_score=" $ CivilianApproachScore
            @ "probes_left=" $ CivilianProbes @ "best_score=" $ BestScore
            @ "rescue_move_selected=" $ string(bMove && BestMovePlanner == "civilian_rescue")
            @ CivilianMedicalEvidence);

    // Avoid burning whole turns on overwatch forever when no objective, attack
    // or useful move can be found. An unknown scripted objective needs a human.
    if ((!bHavePlan || (BestScore <= 2.0 && MeaningfulActionsThisTurn == 0))
        && !bCombatThreats && !bSweepReserve)
    {
        if (bPatrolActive && AutoEndTurn && PatrolAmbushPlanner != none
            && PatrolAmbushPlanner.CanWaitForContact()
            && !class'APX_MissionPlanner'.static.HasActiveMissionDeadline()
            && PatrolScout != none
            && !class'APX_MissionPlanner'.static.HasBleedingSquadmate(PatrolScout)
            && !class'APX_MissionPlanner'.static.ShouldEvacuate(PatrolScout))
        {
            // A finite wait is an explicit plan after a real staging order;
            // no global watchdog suspension or counterfeit action.
            if (MissionRecorder != none)
                MissionRecorder.Marker("patrol_ambush_wait",
                    "group=" $ PatrolAmbushPlanner.CurrentGroupID()
                    @ "phase=" $ string(PatrolAmbushPlanner.CurrentPhase())
                    @ "completed=" $ PatrolAmbushPlanner.ConfirmedWaitCount());
            PatrolAmbushPlanner.NoteWaitRequested(PlayerState.PlayerTurnCount);
            RequestEndTurn(PC); // Native confirmed end-turn ticket still applies.
            return;
        }
        if (MeaningfulActionsThisTurn == 0)
        {
            if (FocusBattle != none
                && FocusBattle.MapData.ActiveMission.sType == "SabotageCC")
                StopWithStatus("SabotageCC: no currently verified native X4 route; see objective_recovery_scan",
                    StatusNoPlan);
            else
                StopWithStatus("No constructive action or understood mission goal", StatusNoPlan);
            // Preserve the existing stop boundary before optional detail consumes the record budget.
            if (MissionRecorder != none)
            {
                for (MoveStopIndex = 0; MoveStopIndex < MoveStopDiagnostics.Length; ++MoveStopIndex)
                {
                    MoveStopDiagnostic = MoveStopDiagnostics[MoveStopIndex];
                    MissionRecorder.Marker("no_plan_move_scan", MoveStopDiagnostic
                        @ "visible=" $ string(bVisibleThreats)
                        @ "remembered=" $ RecentContacts.Length
                        @ "combat_threats=" $ string(bCombatThreats)
                        @ "best_score=" $ BestScore @ "omitted=" $ MoveStopOmitted);
                }
            }
            return;
        }
    }
    if (!bHavePlan)
    {
        if (AutoEndTurn)
        {
            RequestEndTurn(PC);
        }
        else
            StopWithStatus("Turn complete; automatic end turn is disabled", StatusNoPlan);
        return;
    }

    // Transfer the winning plan once, after all unit scans and early turn exits.
    Plan.BestUnit = BestUnit;
    Plan.BestAction = BestAction;
    Plan.BestTargetIndex = BestTargetIndex;
    Plan.BestScore = BestScore;
    Plan.bMove = bMove;
    Plan.bArea = bArea;
    Plan.BestMovePlanner = BestMovePlanner;
    Plan.BestMissionContactEvidence = BestMissionContactEvidence;
    Plan.BestPath = BestPath;
    Plan.BestLocations = BestLocations;
    Plan.BestAim = BestAim;
    Plan.PlayerRef = PlayerRef;
    Plan.PlayerState = PlayerState;
    Plan.FocusBattle = FocusBattle;
    Plan.FocusHistoryIndex = FocusHistoryIndex;
    Plan.FocusTargetID = FocusTargetID;
    Plan.NativeStrikeAttackerID = NativeStrikeAttackerID;
    Plan.RangedTargetID = RangedTargetID;
    Plan.bFocusedGoal = bFocusedGoal;
    Plan.bNativeStrikeOnly = bNativeStrikeOnly;
    Plan.bRangedFocusGoal = bRangedFocusGoal;
    Plan.bAnyReadyObjective = bAnyReadyObjective;
    Plan.bSquadUrgentHealAvailable = bSquadUrgentHealAvailable;
    Plan.CivilianMargin = CivilianMargin;
    Plan.CivilianDelay = CivilianDelay;
    Plan.bCombatThreats = bCombatThreats;
    Plan.bVisibleThreats = bVisibleThreats;
    Plan.RemainingContactLOS = RemainingContactLOS;
    Plan.RemainingContactTiles = RemainingContactTiles;
    Plan.RemainingRoutineContactChecks = RemainingRoutineContactChecks;
    Plan.RemainingConcealmentChecks = RemainingConcealmentChecks;
    Plan.RemainingTempoCoverChecks = RemainingTempoCoverChecks;
    Plan.ContactSnapshotUnits = ContactSnapshotUnits;
    Plan.bContactSnapshotComplete = bContactSnapshotComplete;
    Plan.DelayedThreatEnemies = DelayedThreatEnemies;
    Plan.ExplosionSnapshot = ExplosionSnapshot;
    Plan.FireOrder = FireOrder;
    Plan.TargetReview = TargetReview;
    Plan.ConeTeam = ConeTeam;
    Plan.PullView = PullView;
    Plan.LastSoldier = LastSoldier;
    Plan.Approach = Approach;
    Plan.AidTiming = AidTiming;
    Plan.PairOpening = PairOpening;
    Plan.ContactOpening = ContactOpening;
    Plan.RegenReview = RegenReview;
    Plan.bObservedAid = bObservedAid;
    Plan.PoisonExitOffers = PoisonExitOffers;
    Plan.PoisonExitUnitID = PoisonExitUnitID;
    Plan.PoisonExitScore = PoisonExitScore;
    Plan.MobilityUnitID = MobilityUnitID;
    Plan.MobilityDestination = MobilityDestination;
    Plan.bSelectedRoute = bSelectedRoute;
    Plan.bSelectedFirstBlue = bSelectedFirstBlue;
    Plan.SelectedRouteUnitID = SelectedRouteUnitID;
    Plan.SelectedRouteDestination = SelectedRouteDestination;
    Plan.BestRouteGoal = BestRouteGoal;
    Plan.bPreContactChoice = bPreContactChoice;
    Plan.bPatrolActive = bPatrolActive;
    Plan.bPostOpeningCheck = bPostOpeningCheck;
    Plan.bPostOpeningCoverMove = bPostOpeningCoverMove;
    Plan.bSelectedPatrolMove = bSelectedPatrolMove;
    Plan.bSelectedPatrolReaction = bSelectedPatrolReaction;
    Plan.PatrolApproachUnitID = PatrolApproachUnitID;
    Plan.PatrolApproachDestination = PatrolApproachDestination;
    Plan.PatrolReactionUnitID = PatrolReactionUnitID;
    Plan.PatrolReactionAbilityID = PatrolReactionAbilityID;
    Plan.bCoordinateOpening = bCoordinateOpening;
    Plan.AmbushOutcome = AmbushOutcome;
    Plan.bContactReactionSelected = bContactReactionSelected;
    Plan.ComparedRepeatArmID = ComparedRepeatArmID;
    Plan.RepeatGain = RepeatGain;
    Plan.bRoutineOverwatchContext = bRoutineOverwatchContext;
    Plan.bEntryDelay = bEntryDelay;
    Plan.bRoutineOverwatchHold = bRoutineOverwatchHold;
    Plan.SweepRiskActors = SweepRiskActors;
    Plan.SweepRecoveryUnit = SweepRecoveryUnit;
    Plan.bSweepReserve = bSweepReserve;
    Plan.Ability = Ability;
    DispatchDecision(PC, Plan);
}

/** Preserve the decision's early exits. A failed gate must never reach the native call or its receipt. */
private function DispatchDecision(XComTacticalController PC, out DecisionDispatch Plan)
{
    if (!RefineSelectedShot(Plan))
        return;
    ReviewLinkedOrder(Plan);
    if (!ReviewSelectedRetreat(Plan))
        return;
    if (!ValidateSelectedApproach(Plan))
        return;
    PrepareSelectedRoute(Plan);
    CaptureOrderPreview(Plan);
    if (Plan.bMove)
    {
        if (!SubmitSelectedMove(PC, Plan))
            return;
    }
    else
    {
        if (!RefreshSelectedArea(Plan))
            return;
        if (!RefreshSelectedAbility(Plan))
            return;
        if (!SubmitSelectedAbility(PC, Plan))
            return;
    }
    RecordSubmittedOrder(Plan);
}

/** Refine the winner only after the squad comparison. Stop on stale history or a blocked evacuation. */
private function bool RefineSelectedShot(out DecisionDispatch Plan)
{
    // Only refine the winning ordinary shot. Preserve every non-shot winner
    // and never feed a two-action value into the single-action competition.
    if (Plan.FireOrder != none && !Plan.bMove && !Plan.bArea)
    {
        if (!CurrentFireDecision(Plan.FocusHistoryIndex, Plan.PlayerRef.ObjectID))
        {
            UntilDecision = FMax(0.25, DecisionInterval);
            return false;
        }
        if (Plan.FireOrder.Evaluate(self, Plan.TargetReview, DetonationCaptureFrame, Plan.DelayedThreatEnemies,
            Plan.bAnyReadyObjective || Plan.bSquadUrgentHealAvailable || Plan.CivilianMargin >= 0 || Plan.bPatrolActive
            || PatrolAmbushPlanner.HasActiveStaging() || Plan.bFocusedGoal || Plan.bNativeStrikeOnly
            || DetonationDecisionHistory != INDEX_NONE, (Plan.bRangedFocusGoal ? Plan.RangedTargetID : 0),
            Plan.BestUnit, Plan.BestAction, Plan.BestTargetIndex, Plan.BestScore))
        {
            Plan.BestUnit = Plan.FireOrder.ChosenUnit;
            Plan.bPairedFire = true;
            Plan.BestAction = Plan.FireOrder.ChosenAction;
            Plan.BestTargetIndex = Plan.FireOrder.ChosenSlot;
            Plan.BestScore = Plan.FireOrder.ChosenValue;
            Plan.BestLocations.Length = 0;
        }
        if (MissionRecorder != none)
            MissionRecorder.QueueRoutineOverwatchMarker("fire_order", Plan.FireOrder.Describe(Plan.FocusHistoryIndex, Plan.PlayerRef.ObjectID));
        if (!CurrentFireDecision(Plan.FocusHistoryIndex, Plan.PlayerRef.ObjectID) || Plan.FireOrder.NeedsRetry())
        {
            if (Plan.FireOrder.NeedsRetry())
                RejectedFireFrame = DetonationCaptureFrame;
            UntilDecision = FMax(0.25, DecisionInterval);
            return false;
        }
    }

    // Re-read the current native mission state at the actual Evac submission
    // boundary, before caching ownership or preparing a chosen action record.
    if (!Plan.bMove)
    {
        Plan.Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(
            Plan.BestAction.AbilityObjectRef.ObjectID));
        if (Plan.Ability != none && Plan.Ability.GetMyTemplateName() == 'Evac'
            && class'APX_MissionPlanner'.static.IsRequiredSweepEvacuationBlocked(Plan.BestUnit))
        {
            if (MissionRecorder != none)
                MissionRecorder.Marker("evacuation_blocked",
                    "scope=dispatch reason=required_commander_sweep_pending"
                    @ "unit=" $ Plan.BestUnit.ObjectID);
            UntilDecision = FMax(0.25, DecisionInterval);
            return false;
        }
    }
    return true;
}

/** Preserve urgent objectives, area plans, active paired tactics and focus.
 * Only an uncommitted basic shot can be exchanged for a source attack.
 */
private function ReviewLinkedOrder(out DecisionDispatch Plan)
{
    if (Plan.TargetReview == none || Plan.Ability == none || Plan.bMove || Plan.bArea || Plan.bPairedFire
        || Plan.bAnyReadyObjective || Plan.bSquadUrgentHealAvailable || Plan.CivilianMargin >= 0
        || Plan.bFocusedGoal || Plan.bNativeStrikeOnly || Plan.bRangedFocusGoal || Plan.bPatrolActive
        || DetonationDecisionHistory != INDEX_NONE || PatrolAmbushPlanner.HasActiveStaging()
        || Plan.Ability.GetMyTemplateName() != 'StandardShot')
        return;
    if (!Plan.TargetReview.SourceFirst(self, Plan.Approach, Plan.PlayerRef.ObjectID, Plan.FocusHistoryIndex,
        Plan.BestUnit, Plan.BestAction, Plan.BestTargetIndex, Plan.BestScore))
        return;
    if (MissionRecorder != none)
        MissionRecorder.Marker("linked_order", "deferred=" $ Plan.BestUnit.ObjectID
            @ "first=" $ Plan.TargetReview.FirstActor.ObjectID @ "history=" $ Plan.FocusHistoryIndex);
    Plan.BestUnit = Plan.TargetReview.FirstActor;
    Plan.BestAction = Plan.TargetReview.FirstAction;
    Plan.BestTargetIndex = Plan.TargetReview.FirstSlot;
    Plan.BestScore = Plan.TargetReview.FirstScore;
    Plan.BestLocations.Length = 0;
    Plan.Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Plan.BestAction.AbilityObjectRef.ObjectID));
    Plan.TargetReview.BindWinner(Plan.BestUnit, Plan.BestAction, Plan.BestTargetIndex, Plan.BestScore);
}

/** Compare a retained retreat and team support without replacing a paired shot. */
private function bool ReviewSelectedRetreat(out DecisionDispatch Plan)
{
    local bool bConeMove;

    // Only the final stationary winner may yield to its own retained
    // combat route. Do not disturb a partner plan or the last soldier.
    if (!Plan.bMove && !Plan.bArea && !Plan.bPairedFire && Plan.LastSoldier == none && Plan.BestUnit != none
        && Plan.bVisibleThreats && Plan.DelayedThreatEnemies.Length >= 1 && Plan.DelayedThreatEnemies.Length <= 8
        && Plan.BestScore > 2.0 && RejectedContactFrame != DetonationCaptureFrame
        && Plan.Ability != none && (Plan.Ability.GetMyTemplateName() == 'StandardShot'
            || Plan.Ability.GetMyTemplateName() == 'SniperStandardFire' || Plan.Ability.GetMyTemplateName() == 'PistolStandardShot'))
    {
        if (!CurrentFireDecision(Plan.FocusHistoryIndex, Plan.PlayerRef.ObjectID) || !Plan.Approach.CurrentMap())
            return false;
        Plan.ConeReview = new(self) class'APX_ConeRetreat';
        bConeMove = Plan.ConeReview.Compare(self, Plan.BestUnit, Plan.FocusHistoryIndex, Plan.BestAction, Plan.BestTargetIndex,
            Plan.DelayedThreatEnemies, Plan.AidTiming, Plan.ExplosionSnapshot,
            Plan.ConeReview.CapturePriorities(Plan.bAnyReadyObjective, Plan.bSquadUrgentHealAvailable,
                Plan.CivilianMargin >= 0, Plan.bPatrolActive, PatrolAmbushPlanner.HasActiveStaging(),
                Plan.bFocusedGoal, Plan.bNativeStrikeOnly, Plan.bRangedFocusGoal, DetonationDecisionHistory != INDEX_NONE),
            Plan.ContactSnapshotUnits, Plan.bContactSnapshotComplete, Plan.RemainingConcealmentChecks,
            Plan.RemainingTempoCoverChecks, Plan.RemainingRoutineContactChecks, Plan.RemainingContactTiles, Plan.RemainingContactLOS);
        if (!CurrentFireDecision(Plan.FocusHistoryIndex, Plan.PlayerRef.ObjectID) || !Plan.Approach.CurrentMap())
            return false;
        if (MissionRecorder != none)
            MissionRecorder.QueueRoutineOverwatchMarker("cone_retreat", Plan.ConeReview.Describe(Plan.BestScore));
        if (bConeMove)
        {
            Plan.BestPath = Plan.ConeReview.Path;
            Plan.BestMovePlanner = "cone_retreat";
            Plan.BestScore = Plan.ConeReview.MoveScore;
            Plan.BestMissionContactEvidence = "";
            Plan.BestLocations.Length = 0;
            Plan.bMove = true;
            Plan.bSelectedRoute = false;
            Plan.bSelectedFirstBlue = false;
        }
        else if (Plan.ConeTeam != none && Plan.ConeReview.bSupportWindow)
        {
            if (Plan.ConeTeam.Evaluate(self, Plan.Approach, Plan.ConeReview, Plan.FocusHistoryIndex, Plan.BestUnit, Plan.BestAction, Plan.BestTargetIndex))
            {
                Plan.BestUnit = Plan.ConeTeam.Selected.Actor;
                Plan.BestAction = Plan.ConeTeam.Selected.Action;
                Plan.BestTargetIndex = Plan.ConeTeam.Selected.Slot;
                Plan.BestScore = Plan.ConeTeam.Selected.Value;
                Plan.BestLocations.Length = 0;
                Plan.TargetReview.BindWinner(Plan.BestUnit, Plan.BestAction, Plan.BestTargetIndex, Plan.BestScore);
            }
            if (!CurrentFireDecision(Plan.FocusHistoryIndex, Plan.PlayerRef.ObjectID) || !Plan.Approach.CurrentMap())
                return false;
            if (MissionRecorder != none)
                MissionRecorder.QueueRoutineOverwatchMarker("cone_support", Plan.ConeTeam.Describe(Plan.BestUnit, Plan.BestAction, Plan.BestTargetIndex));
        }
    }
    return true;
}

/** Check current ownership, map, remaining movement and support before any diagnostic preview. */
private function bool ValidateSelectedApproach(out DecisionDispatch Plan)
{
    local bool bCheckAid;

    // Reject a comparison that no longer belongs to this decision.
    if (!bEnabled || (Plan.PullView != none && (!Plan.PullView.CurrentDecision()
        || !CurrentFireDecision(Plan.FocusHistoryIndex, Plan.PlayerRef.ObjectID) || !Plan.Approach.CurrentMap()))
        || (RepeatRisk != none && RepeatRisk.Delayed != none
        && (!IsCurrentAidDecision(Plan.FocusHistoryIndex) || !RepeatRisk.IsCurrent())))
    {
        UntilDecision = FMax(0.25, DecisionInterval);
        return false;
    }
    // Reject stale planning before preparing a receipt. A native refusal
    // remains distinct from this read-only decision boundary.
    bCheckAid = !Plan.bArea && Plan.AidTiming != none && Plan.AidTiming.MatchesOrder(Plan.BestUnit, Plan.BestAction, Plan.bMove, Plan.BestMovePlanner);
    // A pre-stop Sweep move must still belong to the active player and
    // have a current native StandardMove offer after all route checks.
    Plan.bCheckApproach = !Plan.bArea && (bCheckAid || Plan.bSweepReserve || (Plan.bMove && (Plan.ContactOpening != none || Plan.SweepRecoveryUnit != none))
        || (Plan.ComparedRepeatArmID > 0 && ((Plan.bMove && Plan.RepeatGain > 0.0)
            || (!Plan.bMove && Plan.BestAction.AbilityObjectRef.ObjectID == Plan.ComparedRepeatArmID)))
        || (!Plan.bMove && Plan.CivilianDelay != none && Plan.CivilianMargin >= 0)
        || (Plan.bMove && (Plan.BestMovePlanner == "civilian_rescue" || Plan.BestMovePlanner == "civilian_progress")
            && Plan.CivilianMargin >= 0)
        || (Plan.PairOpening != none && Plan.PairOpening.Tracks(Plan.BestUnit, Plan.BestAction, Plan.BestTargetIndex, Plan.bMove, Plan.BestMovePlanner))
        || (Plan.PullView != none && Plan.PullView.RetreatMoverID == Plan.BestUnit.ObjectID)
        || (Plan.bMove && Plan.BestMovePlanner == "mission" && Plan.PullView != none
            && Plan.PullView.ComparedMovers.Find(Plan.BestUnit.ObjectID) != INDEX_NONE)
        || (Plan.ConeReview != none && Plan.ConeReview.bCompared)
        || (!Plan.bMove && (Plan.AmbushOutcome == "correction" || (Plan.bCoordinateOpening && Plan.BestTargetIndex >= 0)
        || Plan.bContactReactionSelected || Plan.Approach.HasGap()
        || Plan.Approach.TargetsBind(Plan.BestAction, Plan.BestTargetIndex, Plan.FocusHistoryIndex)))
        || (Plan.bMove && (Plan.BestMovePlanner == "ambush_preparation" || (Plan.bSelectedRoute && Plan.Approach.HasGap()))));
    if (Plan.bCheckApproach && (!CurrentFireDecision(Plan.FocusHistoryIndex, Plan.PlayerRef.ObjectID)
        || (Plan.ConeTeam != none && !Plan.ConeTeam.Ready(self, Plan.Approach))
        || (!Plan.bMove && Plan.PairOpening != none && Plan.PairOpening.Matches(Plan.BestUnit, Plan.BestAction, Plan.BestTargetIndex)
            && !Plan.PairOpening.Ready())
        || (bCheckAid && !Plan.AidTiming.CurrentCast(Plan.Approach, Plan.PlayerRef.ObjectID, Plan.FocusHistoryIndex,
            Plan.BestAction, Plan.bMove, Plan.BestTargetIndex))
        || !Plan.Approach.Ready(self, Plan.PlayerRef.ObjectID, Plan.FocusHistoryIndex, Plan.BestUnit, Plan.bMove, Plan.BestPath,
            Plan.BestAction, Plan.BestTargetIndex)
        || (Plan.bSweepReserve && SweepReserveReason(Plan.BestUnit, Plan.BestAction, Plan.BestTargetIndex, Plan.PlayerRef.ObjectID,
            Plan.PlayerState.PlayerTurnCount, Plan.FocusHistoryIndex, Plan.FocusBattle, Plan.ExplosionSnapshot, Plan.SweepRiskActors) != "unsafe_route")
        || (Plan.SweepRecoveryUnit != none && (Plan.BestUnit != Plan.SweepRecoveryUnit
            || !class'APX_MissionPlanner'.static.HasSweepMovePoints(Plan.SweepRecoveryUnit)))
        || !CurrentFireDecision(Plan.FocusHistoryIndex, Plan.PlayerRef.ObjectID)))
    {
        if (MissionRecorder != none && bCheckAid)
            MissionRecorder.QueueRoutineOverwatchMarker("aid_timing", "reason=order_changed");
        else if (MissionRecorder != none)
            MissionRecorder.QueueRoutineOverwatchMarker("contact_choice", "gate=order_changed");
        // A persistent, inconsistent native offer cannot cause an endless
        // retry. Pauses, OFF, a new frame or a new player never consume it.
        if (CurrentFireDecision(Plan.FocusHistoryIndex, Plan.PlayerRef.ObjectID) && Plan.Approach.CurrentMap())
        {
            if (RejectedContactFrame == DetonationCaptureFrame)
            {
                StopWithStatus("Contact order still unavailable after replanning", StatusNoPlan);
                return false;
            }
            RejectedContactFrame = DetonationCaptureFrame;
        }
        UntilDecision = FMax(0.25, DecisionInterval);
        return false;
    }
    if (MissionRecorder != none && Plan.Approach.HasGap())
        MissionRecorder.QueueRoutineOverwatchMarker("contact_choice", Plan.Approach.Describe(Plan.BestUnit.ObjectID, Plan.bMove, Plan.BestScore));
    return true;
}

/** Replace a nonurgent, confirmed direct opening with one verified door
 * interaction. Replan the shot after the visibility manager updates.
 */
private function PrepareCoverDoor(out DecisionDispatch Plan)
{
    local XComGameState_Ability Shot, DoorAbility;
    local AvailableAction Toggle;
    local int TargetID, Slot;

    if (!Plan.bCoordinateOpening || Plan.AmbushOutcome != "opening" || Plan.bMove || Plan.bArea
        || !Plan.BestUnit.IsConcealed() || Plan.BestTargetIndex < 0
        || Plan.BestTargetIndex >= Plan.BestAction.AvailableTargets.Length
        || Plan.BestAction.AvailableTargets[Plan.BestTargetIndex].AdditionalTargets.Length != 0
        || !Plan.bContactSnapshotComplete || Plan.bPatrolActive || Plan.bCheckApproach
        || Plan.bSquadUrgentHealAvailable || Plan.bAnyReadyObjective || Plan.CivilianMargin >= 0
        || DetonationDecisionHistory != INDEX_NONE || HasAmbushStationaryHazard(Plan.BestUnit)
        || class'APX_MissionPlanner'.static.HasActiveMissionDeadline()
        || class'APX_MissionPlanner'.static.ShouldEvacuate(Plan.BestUnit)
        || class'APX_MissionPlanner'.static.HasBleedingSquadmate(Plan.BestUnit)
        || !Plan.Approach.CurrentMap() || !CurrentFireDecision(Plan.FocusHistoryIndex, Plan.PlayerRef.ObjectID)
        || !CanUseAction(Plan.BestUnit, Plan.BestAction, Plan.BestTargetIndex))
        return;
    TargetID = Plan.BestAction.AvailableTargets[Plan.BestTargetIndex].PrimaryTarget.ObjectID;
    Shot = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Plan.BestAction.AbilityObjectRef.ObjectID));
    if (Shot == none || Shot.GetMyTemplate() == none || (Shot.GetMyTemplateName() != 'StandardShot'
        && Shot.GetMyTemplateName() != 'SniperStandardFire' && Shot.GetMyTemplateName() != 'PistolStandardShot')
        || !Shot.MayBreakConcealmentOnActivation(TargetID))
        return;
    Slot = class'APX_DoorCrossing'.static.FindCoverSlot(Plan.BestUnit, TargetID, Plan.FocusHistoryIndex, Toggle);
    if (Slot < 0 || !CanUseAction(Plan.BestUnit, Toggle, Slot))
        return;
    Plan.ScreenTargetID = TargetID;
    Plan.BestAction = Toggle;
    Plan.BestTargetIndex = Slot;
    Plan.BestLocations.Length = 0;
    Plan.FireOrder = none;
    Plan.TargetReview = none;
    if (MissionRecorder != none)
    {
        DoorAbility = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Toggle.AbilityObjectRef.ObjectID));
        MissionRecorder.RecordCombatCheck(Plan.BestUnit, DoorAbility, Plan.FocusHistoryIndex, Slot,
            "door_crossing", Plan.BestScore);
    }
}

/** Replace a qualifying route with at most one legal preparation, leaving the next move to replanning. */
private function PrepareSelectedRoute(out DecisionDispatch Plan)
{
    local int DoorSlot;
    local AvailableAction RunAction;
    local array<vector> GrappleLocations;

    if (!Plan.bMove && Plan.bCoordinateOpening && Plan.AmbushOutcome == "opening")
        PrepareCoverDoor(Plan);

    // A non-urgent route may justify one native preparation. Never queue the projected move or shot.
    if (Plan.bMove && !Plan.bArea && Plan.bVisibleThreats && Plan.BestMovePlanner == "mission"
        && Plan.MobilityUnitID == Plan.BestUnit.ObjectID && Plan.BestPath.Length > 1
        && Plan.BestPath[Plan.BestPath.Length - 1] == Plan.MobilityDestination
        && !Plan.bCheckApproach && !Plan.bSquadUrgentHealAvailable && !Plan.bAnyReadyObjective && !Plan.bPatrolActive
        && Plan.CivilianMargin < 0 && DetonationDecisionHistory == INDEX_NONE && Plan.BestScore > 2.0
        && !class'APX_MissionPlanner'.static.HasActiveMissionDeadline()
        && !class'APX_MissionPlanner'.static.HasBleedingSquadmate(Plan.BestUnit)
        && CanUseMove(Plan.BestUnit, Plan.BestPath) && CurrentFireDecision(Plan.FocusHistoryIndex, Plan.PlayerRef.ObjectID))
    {
        // Prefer reaching the exact endpoint while retaining all AP. Never pay for both preparations.
        if (Plan.BestUnit.FindAbility('Grapple').ObjectID > 0 && Plan.Approach.CurrentMap()
            && class'APX_RepositionPlanner'.static.PrepareGrapple(Plan.BestUnit, Plan.MobilityDestination, Plan.DelayedThreatEnemies,
                Plan.FocusHistoryIndex, RunAction, GrappleLocations, 0, MissionRecorder, Plan.BestScore)
            && CanUseAction(Plan.BestUnit, RunAction, INDEX_NONE) && Plan.Approach.CurrentMap())
        {
            Plan.bGrappling = true;
            Plan.bMove = false;
            Plan.BestLocations = GrappleLocations;
            Plan.BestAction = RunAction;
            Plan.BestTargetIndex = INDEX_NONE;
        }
        else if (Plan.BestUnit.FindAbility('RunAndGun').ObjectID > 0
            && class'APX_RepositionPlanner'.static.PrepareRun(Plan.BestUnit, Plan.BestPath, Plan.DelayedThreatEnemies,
                Plan.FocusHistoryIndex, RunAction, 0, MissionRecorder, Plan.BestScore)
            && CanUseAction(Plan.BestUnit, RunAction, 0))
        {
            Plan.bPreparingRun = true;
            Plan.bMove = false;
            Plan.BestLocations.Length = 0;
            Plan.BestAction = RunAction;
            Plan.BestTargetIndex = 0;
        }
    }
    // Open only the next crossing of a quiet mission route. The movement itself must be planned again.
    if (Plan.bMove && !Plan.bArea && (!Plan.bVisibleThreats || Plan.BestUnit.IsConcealed())
        && Plan.FireOrder == none && Plan.BestMovePlanner == "mission"
        && !Plan.bCheckApproach && !Plan.bSquadUrgentHealAvailable && !Plan.bAnyReadyObjective && !Plan.bPatrolActive
        && Plan.CivilianMargin < 0 && DetonationDecisionHistory == INDEX_NONE && Plan.BestScore > 2.0
        && Plan.BestUnit.FindAbility('Interact_OpenDoor').ObjectID > 0
        && !class'APX_MissionPlanner'.static.HasActiveMissionDeadline()
        && !class'APX_MissionPlanner'.static.HasBleedingSquadmate(Plan.BestUnit)
        && CanUseMove(Plan.BestUnit, Plan.BestPath) && CurrentFireDecision(Plan.FocusHistoryIndex, Plan.PlayerRef.ObjectID)
        && Plan.Approach.CurrentMap())
    {
        DoorSlot = class'APX_DoorCrossing'.static.FindSlot(Plan.BestUnit, Plan.BestPath, Plan.FocusHistoryIndex,
            RunAction, MissionRecorder, Plan.BestScore);
        if (DoorSlot >= 0 && CanUseAction(Plan.BestUnit, RunAction, DoorSlot))
        {
            Plan.bOpeningDoor = true;
            Plan.bMove = false;
            Plan.BestLocations.Length = 0;
            Plan.BestAction = RunAction;
            Plan.BestTargetIndex = DoorSlot;
        }
    }
}

/** Freeze the selected source and capture one diagnostic preview before refreshing the live input. */
private function CaptureOrderPreview(out DecisionDispatch Plan)
{
    local string TargetFields;
    local string RegenEvidence;

    // Pin the owned source before the recorder reads previews and the area planner refreshes targets.
    Plan.OrderGuard = new(self) class'APX_OrderGuard';
    Plan.OrderGuard.Capture(Plan.BestUnit, Plan.bMove, Plan.BestAction);
    // Freeze diagnostic previews before submitting; the resulting history may
    // change hit chances and health before the accepted-result record is made.
    if (MissionRecorder != none)
    {
        if (Plan.bObservedAid && IsCurrentAidDecision(Plan.FocusHistoryIndex))
            MissionRecorder.QueueRoutineOverwatchMarker("aid_plan", class'APX_AidReview'.static.Plan(
                Plan.FocusHistoryIndex, Plan.BestUnit.ObjectID, Plan.bMove, Plan.bArea, Plan.BestAction.AbilityObjectRef.ObjectID,
                Plan.BestTargetIndex, Plan.BestScore));
        if (Plan.PoisonExitOffers > 0 && IsCurrentAidDecision(Plan.FocusHistoryIndex))
            MissionRecorder.QueueRoutineOverwatchMarker("poison_exit_choice",
                DescribePoisonChoice(Plan.PoisonExitOffers, Plan.PoisonExitUnitID, Plan.PoisonExitScore,
                    Plan.BestUnit.ObjectID, Plan.BestScore, Plan.bMove, Plan.bArea, Plan.BestMovePlanner));
        if (Plan.RegenReview != none)
        {
            RegenEvidence = Plan.RegenReview.Describe(Plan.FocusHistoryIndex, Plan.BestUnit, Plan.BestAction,
                Plan.BestTargetIndex, Plan.bMove, Plan.bArea, Plan.BestScore);
            if (RegenEvidence != "")
                MissionRecorder.Marker("regeneration_choice", RegenEvidence);
        }
        if (Plan.bMove)
            MissionRecorder.PrepareChosenMove(Plan.BestUnit, Plan.BestPath, Plan.BestScore);
        else if (Plan.bArea)
            MissionRecorder.PrepareChosenArea(Plan.BestUnit, Plan.BestAction, Plan.BestTargetIndex, Plan.BestScore,
                Plan.BestAim, Plan.BestLocations);
        else
        {
            if (Plan.ScreenTargetID > 0)
                TargetFields = "|door_plan=close|preserved_target=" $ Plan.ScreenTargetID;
            else if (Plan.bOpeningDoor)
                TargetFields = "|door_plan=open";
            else if (Plan.bGrappling)
                TargetFields = "|grapple_x=" $ Plan.MobilityDestination.X $ "|grapple_y=" $ Plan.MobilityDestination.Y
                    $ "|grapple_z=" $ Plan.MobilityDestination.Z;
            else if (Plan.TargetReview != none)
                TargetFields = Plan.TargetReview.Describe(self, MissionRecorder, Plan.FocusHistoryIndex,
                    Plan.BestUnit, Plan.BestAction, Plan.BestTargetIndex, Plan.BestScore);
            MissionRecorder.PrepareChosenAction(Plan.BestUnit, Plan.BestAction, Plan.BestTargetIndex, Plan.BestScore, TargetFields, Plan.TargetReview);
        }
    }
}

/** Attempt exactly one checked native move. Return whether the engine was called, including refusal. */
private function bool SubmitSelectedMove(XComTacticalController PC, out DecisionDispatch Plan)
{
    local int MoveAPBefore;

    // Inspect one already selected route using leftover work, before the
    // native move replaces the action context and the threat snapshot.
    if (Plan.bPostOpeningCheck && CanUseMove(Plan.BestUnit, Plan.BestPath))
        Plan.bPostOpeningCoverMove = class'APX_PatrolAmbushPlanner'.static.QualifiesPostOpeningCoverMove(
            Plan.BestUnit, Plan.BestPath, Plan.PlayerRef.ObjectID, Plan.FocusHistoryIndex,
            Plan.RemainingContactLOS, Plan.RemainingTempoCoverChecks, Plan.RemainingConcealmentChecks, Plan.ExplosionSnapshot);
    OwnedAbilityID = 0;
    OwnedSourceID = 0;
    OwnedActionContext = none;
    if (PC.m_kPathingPawn == none)
    {
        StopWithStatus("Movement visualizer is unavailable", StatusRejected);
        return false;
    }
    Plan.bLeftWhileConcealed = Plan.BestPath.Length > 1 && Plan.BestPath[0] == Plan.BestUnit.TileLocation
        && Plan.BestUnit.IsConcealed();
    if (Plan.BestMovePlanner == "mission")
        Plan.DispatchedContactEvidence = BuildDispatchedMissionContact(Plan.BestUnit, Plan.BestPath, Plan.BestMissionContactEvidence,
            Plan.RemainingContactTiles, Plan.RemainingRoutineContactChecks, Plan.RemainingContactLOS);
    else if (Plan.BestMovePlanner == "contact_search")
        Plan.DispatchedContactEvidence = Plan.BestMissionContactEvidence;
    // The native call can consume AP before the console trace is written.
    MoveAPBefore = Plan.BestUnit.NumActionPoints();
    if (Plan.bCheckApproach && (!Plan.Approach.CurrentMap() || !CurrentFireDecision(Plan.FocusHistoryIndex, Plan.PlayerRef.ObjectID)))
    {
        UntilDecision = FMax(0.25, DecisionInterval);
        return false;
    }
    if (!PermitSubmission(PC, Plan.OrderGuard, Plan.BestUnit, Plan.FocusHistoryIndex, Plan.PlayerRef.ObjectID, true,
        Plan.BestPath, Plan.BestAction, Plan.BestTargetIndex, Plan.bArea, Plan.BestLocations))
        return false;
    // The native helper copies cursor waypoints. Clear them only for a confirmed local move.
    PC.m_kPathingPawn.ClearAllWaypoints();
    Plan.bSuccess = PC.GameStateMoveUnitSingle(XGUnit(Plan.BestUnit.GetVisualizer()), Plan.BestPath);
    `log("Move unit" @ Plan.BestUnit.ObjectID @ "tiles" @ Plan.BestPath.Length
        @ "to" @ Plan.BestPath[Plan.BestPath.Length - 1].X @ Plan.BestPath[Plan.BestPath.Length - 1].Y
        @ Plan.BestPath[Plan.BestPath.Length - 1].Z @ "score" @ Plan.BestScore
        @ "AP before" @ MoveAPBefore, , 'AutoplayXCom2');
    return true;
}

/** Recheck the footprint and any protected scenery, then confirm the live decision. */
private function bool RefreshSelectedArea(out DecisionDispatch Plan)
{
    Plan.Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Plan.BestAction.AbilityObjectRef.ObjectID));
    if (Plan.bArea && Plan.Ability != none && (Plan.Ability.GetMyTemplateName() == 'KillZone'
        || Plan.Ability.GetMyTemplateName() == 'RocketLauncher' || Plan.Ability.GetMyTemplateName() == 'ShredderGun'))
    {
        if ((Plan.Ability.GetMyTemplateName() == 'KillZone' && !bSquadOverwatchSafe)
            || (Plan.Ability.GetMyTemplateName() != 'KillZone' && !UseExplosiveGrenades)
            || Plan.BestTargetIndex != 0 || !Plan.Approach.CurrentMap()
            || !CurrentFireDecision(Plan.FocusHistoryIndex, Plan.PlayerRef.ObjectID)
            || !class'APX_WeaponArea'.static.Refresh(AreaPlanner, Plan.BestUnit, Plan.Ability, Plan.FocusHistoryIndex,
                Plan.BestAction, Plan.BestAim, Plan.BestLocations, Plan.DelayedThreatEnemies)
            || !CanUseAction(Plan.BestUnit, Plan.BestAction, 0) || !Plan.Approach.CurrentMap()
            || !CurrentFireDecision(Plan.FocusHistoryIndex, Plan.PlayerRef.ObjectID))
        {
            RememberRejectedAreaPlan(Plan.BestUnit, Plan.BestAction);
            if (MissionRecorder != none)
                MissionRecorder.Marker("weapon_area_rejected", "ability_id=" $ Plan.BestAction.AbilityObjectRef.ObjectID);
            UntilDecision = FMax(0.25, DecisionInterval);
            return false;
        }
    }
    else if (Plan.bArea && !AreaPlanner.PrepareForActivation(
        Plan.BestUnit, Plan.BestAction, Plan.BestAim, Plan.BestLocations))
    {
        RememberRejectedAreaPlan(Plan.BestUnit, Plan.BestAction);
        if (MissionRecorder != none)
            MissionRecorder.Marker("area_revalidation_rejected", "unit=" $ Plan.BestUnit.ObjectID
                @ "ability_id=" $ Plan.BestAction.AbilityObjectRef.ObjectID
                @ "history=" $ `XCOMHISTORY.GetCurrentHistoryIndex()
                @ AreaPlanner.GetPreparationDiagnostic());
        `log("Grenade preview rejected; replanning:" @ AreaPlanner.GetPreparationDiagnostic(), , 'AutoplayXCom2');
        UntilDecision = FMax(0.25, DecisionInterval);
        return false;
    }
    if (!Plan.bArea && Plan.ExplosionSnapshot != none && Plan.ExplosionSnapshot.Environment != none
        && !CheckEnvironmentOrder(Plan.ExplosionSnapshot.Environment, Plan.BestUnit, Plan.BestAction,
            Plan.BestTargetIndex, Plan.FocusHistoryIndex))
        return false;
    if (Plan.bCheckApproach && (!Plan.Approach.CurrentMap() || !CurrentFireDecision(Plan.FocusHistoryIndex, Plan.PlayerRef.ObjectID)))
    {
        UntilDecision = FMax(0.25, DecisionInterval);
        return false;
    }
    if (Plan.FireOrder != none && !Plan.bArea && !CurrentFireDecision(Plan.FocusHistoryIndex, Plan.PlayerRef.ObjectID))
    {
        UntilDecision = FMax(0.25, DecisionInterval);
        return false;
    }
    return true;
}

/** Recheck the exact skill, weapon and target after previews, with a bounded retry for stale input. */
private function bool RefreshSelectedAbility(out DecisionDispatch Plan)
{
    // Cache ownership before submitting; the action may create a hack UI.
    OwnedAbilityID = Plan.BestAction.AbilityObjectRef.ObjectID;
    OwnedSourceID = Plan.BestUnit.ObjectID;
    Plan.Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(OwnedAbilityID));
    // Recheck the selected native input after all comparisons and diagnostic previews.
    if (Plan.Ability == none || Plan.Ability.bRemoved || (Plan.bPreparingRun && (Plan.bArea || Plan.BestTargetIndex != 0
        || !CurrentFireDecision(Plan.FocusHistoryIndex, Plan.PlayerRef.ObjectID) || !CanUseMove(Plan.BestUnit, Plan.BestPath)
        || !class'APX_RepositionPlanner'.static.PrepareRun(Plan.BestUnit, Plan.BestPath, Plan.DelayedThreatEnemies,
            Plan.FocusHistoryIndex, Plan.BestAction, OwnedAbilityID)
        || !CanUseAction(Plan.BestUnit, Plan.BestAction, 0) || !CurrentFireDecision(Plan.FocusHistoryIndex, Plan.PlayerRef.ObjectID)))
        || (Plan.bGrappling && (Plan.bArea || Plan.BestTargetIndex != INDEX_NONE || !Plan.Approach.CurrentMap()
            || !CurrentFireDecision(Plan.FocusHistoryIndex, Plan.PlayerRef.ObjectID) || !CanUseMove(Plan.BestUnit, Plan.BestPath)
            || !class'APX_RepositionPlanner'.static.PrepareGrapple(Plan.BestUnit, Plan.MobilityDestination, Plan.DelayedThreatEnemies,
                Plan.FocusHistoryIndex, Plan.BestAction, Plan.BestLocations, OwnedAbilityID)
            || !CanUseAction(Plan.BestUnit, Plan.BestAction, INDEX_NONE) || !Plan.Approach.CurrentMap()
            || !CurrentFireDecision(Plan.FocusHistoryIndex, Plan.PlayerRef.ObjectID)))
        || (Plan.Ability.GetMyTemplateName() == 'Interact_OpenDoor' && (Plan.bArea || !Plan.Approach.CurrentMap()
            || !CurrentFireDecision(Plan.FocusHistoryIndex, Plan.PlayerRef.ObjectID)
            || (Plan.ScreenTargetID <= 0 && !CanUseMove(Plan.BestUnit, Plan.BestPath))
            || !class'APX_DoorCrossing'.static.Refresh(Plan.BestUnit, Plan.BestPath, Plan.FocusHistoryIndex,
                Plan.BestAction, Plan.BestTargetIndex, Plan.ScreenTargetID)
            || !CanUseAction(Plan.BestUnit, Plan.BestAction, Plan.BestTargetIndex) || !Plan.Approach.CurrentMap()
            || !CurrentFireDecision(Plan.FocusHistoryIndex, Plan.PlayerRef.ObjectID)))
        || ((Plan.Ability.GetMyTemplateName() == 'ChainShot'
        || Plan.Ability.GetMyTemplateName() == 'Suppression' || Plan.Ability.GetMyTemplateName() == 'Demolition'
        || Plan.Ability.GetMyTemplateName() == 'Insanity')
        && (Plan.bArea || !CurrentFireDecision(Plan.FocusHistoryIndex, Plan.PlayerRef.ObjectID)
            || !class'APX_NativeSkill'.static.RefreshOrder(Plan.BestUnit, Plan.Ability, Plan.BestAction, Plan.BestTargetIndex, Plan.FocusHistoryIndex)
            || !CanUseAction(Plan.BestUnit, Plan.BestAction, Plan.BestTargetIndex)
            || !CurrentFireDecision(Plan.FocusHistoryIndex, Plan.PlayerRef.ObjectID))))
    {
        if (CurrentFireDecision(Plan.FocusHistoryIndex, Plan.PlayerRef.ObjectID))
        {
            if (MissionRecorder != none)
                MissionRecorder.Marker("skill_revalidation_rejected", "ability_id=" $ OwnedAbilityID);
            if (RejectedSkillFrame == DetonationCaptureFrame)
            {
                StopWithStatus("Ability still unavailable after replanning", StatusNoPlan);
                return false;
            }
            RejectedSkillFrame = DetonationCaptureFrame;
        }
        UntilDecision = FMax(0.25, DecisionInterval);
        return false;
    }
    return true;
}

/** Submit one checked ability and account for its reaction reserve. Return whether submission was attempted. */
private function bool SubmitSelectedAbility(XComTacticalController PC, out DecisionDispatch Plan)
{
    local bool bCaptureRoutineArm;
    local int RoutineArmSource, RoutineArmAbility, RoutineArmHistory, RoutineArmTurn;
    local name RoutineArmName;

    if (Plan.BestTargetIndex >= 0 && Plan.BestTargetIndex < Plan.BestAction.AvailableTargets.Length)
        Plan.ChosenTargetID = Plan.BestAction.AvailableTargets[Plan.BestTargetIndex].PrimaryTarget.ObjectID;
    if (Plan.bPatrolActive && PatrolAmbushPlanner != none)
    {
        // The opener itself can kill the target or scatter its patrol.
        // Classify the final native action while its source group still exists.
        Plan.PatrolOrderHistory = `XCOMHISTORY.GetCurrentHistoryIndex();
        Plan.bPatrolArm = Plan.bSelectedPatrolReaction && Plan.BestUnit.ObjectID == Plan.PatrolReactionUnitID
            && Plan.BestAction.AbilityObjectRef.ObjectID == Plan.PatrolReactionAbilityID;
        Plan.bPatrolOpener = !Plan.bPatrolArm && PatrolAmbushPlanner.IsActualOpener(
            Plan.BestAction, Plan.BestTargetIndex, Plan.BestUnit);
    }
    if (!PermitSubmission(PC, Plan.OrderGuard, Plan.BestUnit, Plan.FocusHistoryIndex, Plan.PlayerRef.ObjectID, false,
        Plan.BestPath, Plan.BestAction, Plan.BestTargetIndex, Plan.bArea, Plan.BestLocations))
        return false;
    // Freeze IDs and native history before the actual submission, not the candidate scan.
    bCaptureRoutineArm = !Plan.bArea && Plan.Ability != none
        && class'APX_CombatPlanner'.default.OverwatchAbilities.Find(Plan.Ability.GetMyTemplateName()) != INDEX_NONE;
    if (bCaptureRoutineArm)
    {
        if (!Plan.bRoutineOverwatchContext || Plan.BestScore > 2.0)
            RoutineOverwatch.ExcludeFromStreak();
        RoutineArmSource = OwnedSourceID;
        RoutineArmAbility = OwnedAbilityID;
        RoutineArmName = Plan.Ability.GetMyTemplateName();
        RoutineArmTurn = Plan.PlayerState.PlayerTurnCount;
        RoutineArmHistory = `XCOMHISTORY.GetCurrentHistoryIndex();
    }
    if (Plan.bSweepReserve)
        SweepReserve.Spend(RoutineArmTurn, RoutineArmSource, RoutineArmHistory);
    Plan.SubmittedContext = class'XComGameStateContext_Ability'.static.ActivateAbility_ReturnContext(
        Plan.BestAction, Plan.BestTargetIndex, Plan.BestLocations);
    OwnedActionContext = Plan.SubmittedContext;
    Plan.bSuccess = Plan.SubmittedContext != none;
    if (bCaptureRoutineArm)
    {
        if (Plan.bSuccess)
            RoutineOverwatch.NoteAccepted(Plan.PlayerRef.ObjectID, RoutineArmTurn,
                RoutineArmSource, RoutineArmAbility, RoutineArmName, RoutineArmHistory);
        else
            RoutineOverwatch.InvalidateTurn();
    }
    RecordAction(Plan.BestUnit, Plan.BestAction, Plan.BestTargetIndex);
    if (Plan.bSuccess && Plan.bEntryDelay)
    {
        EntryDelayOwner = Plan.PlayerRef.ObjectID;
        EntryDelayTurn = Plan.PlayerState.PlayerTurnCount;
    }
    if (Plan.bSuccess && Plan.bRoutineOverwatchHold)
    {
        RoutinePositionHoldPlayerID = Plan.PlayerRef.ObjectID;
        RoutinePositionHoldTurn = Plan.PlayerState.PlayerTurnCount;
    }
    `log("Ability" @ Plan.Ability.GetMyTemplateName() @ "unit" @ Plan.BestUnit.ObjectID
        @ "target" @ Plan.ChosenTargetID @ "target index" @ Plan.BestTargetIndex @ "score" @ Plan.BestScore
        @ "AP before" @ Plan.BestUnit.NumActionPoints(), , 'AutoplayXCom2');
    return true;
}

/** Record the actual engine result. Only an accepted order advances plan memory and action counters. */
private function RecordSubmittedOrder(out DecisionDispatch Plan)
{
    if (MissionRecorder != none)
    {
        if (Plan.bMove)
            MissionRecorder.ChosenMove(Plan.BestUnit, Plan.BestPath, Plan.BestScore, Plan.bSuccess, Plan.BestMovePlanner,
                Plan.DispatchedContactEvidence);
        else
            MissionRecorder.ChosenAction(Plan.BestUnit, Plan.BestAction, Plan.BestTargetIndex, Plan.BestScore, Plan.bSuccess);
    }
    if (!Plan.bSuccess)
    {
        StopWithStatus("Engine rejected planned action", StatusRejected);
        return;
    }
    if (!Plan.bMove && !Plan.bArea && Plan.FireOrder != none && !Plan.bGrappling && !Plan.bPreparingRun)
        RememberOpening(Plan.FireOrder, Plan.SubmittedContext, Plan.BestUnit.ObjectID, Plan.FocusHistoryIndex);
    if (Plan.bGrappling)
        RecordMove(Plan.BestUnit, Plan.BestPath, false);
    // Only the accepted arm consumes the current preparation. Moving
    // invalidates its firing geometry, even when no alarm was raised.
    if (Plan.bMove || Plan.bContactReactionSelected)
        bRevealedContactPrepared = Plan.bContactReactionSelected;
    if (Plan.bContactReactionSelected && Plan.ContactOpening != none)
    {
        PreparedScout = Plan.ContactOpening.ContactScout;
        PreparedObserver = Plan.ContactOpening.ContactEnemy;
        PreparedOwner = Plan.ContactOpening.ContactOwner;
    }
    if (Plan.bMove && Plan.bPreContactChoice)
        bPreContactPoisonPrepared = true;
    if (!Plan.bMove && Plan.bNativeStrikeOnly && Plan.BestUnit != none
        && Plan.BestUnit.ObjectID == Plan.NativeStrikeAttackerID
        && Plan.ChosenTargetID == Plan.FocusTargetID && Plan.Ability != none
        && Plan.Ability.GetMyTemplateName() == 'DevastatingPunchMP')
        ++NativeOpeningStrikesThisTurn;
    if (Plan.bPatrolActive && PatrolAmbushPlanner != none)
    {
        if (MissionRecorder != none)
        {
            if (Plan.bPatrolArm)
                MissionRecorder.RecordPatrolArm(PatrolAmbushPlanner.CurrentGroupID(),
                    Plan.BestUnit.ObjectID, Plan.Ability.GetMyTemplateName(), Plan.PlayerState.PlayerTurnCount, Plan.PatrolOrderHistory);
            else if (Plan.bPatrolOpener)
                MissionRecorder.RecordPatrolWindow(PatrolAmbushPlanner.CurrentGroupID(),
                    Plan.PlayerState.PlayerTurnCount, Plan.PatrolOrderHistory, 'open');
        }
        PatrolAmbushPlanner.NoteSubmitted(
            Plan.bMove && Plan.bSelectedPatrolMove && Plan.BestUnit != none
                && Plan.BestUnit.ObjectID == Plan.PatrolApproachUnitID
                && Plan.BestPath.Length > 1
                && Plan.BestPath[Plan.BestPath.Length - 1] == Plan.PatrolApproachDestination,
            Plan.bPatrolArm, Plan.bPatrolOpener, !Plan.bCombatThreats && !Plan.bMove && !Plan.bArea && Plan.Ability != none
                && class'APX_CombatPlanner'.default.OverwatchAbilities.Find(Plan.Ability.GetMyTemplateName()) != INDEX_NONE);
    }
    if (Plan.bMove)
    {
        if (Plan.bSelectedRoute && RouteTempo != none && Plan.BestUnit != none
            && Plan.BestPath.Length > 1
            && Plan.BestUnit.ObjectID == Plan.SelectedRouteUnitID
            && Plan.BestPath[Plan.BestPath.Length - 1] == Plan.SelectedRouteDestination)
        {
            RouteTempo.RecordAccepted(Plan.BestUnit.ObjectID, Plan.BestPath[0],
                Plan.BestPath[Plan.BestPath.Length - 1], Plan.BestRouteGoal,
                Plan.PlayerState.PlayerTurnCount, Plan.bSelectedFirstBlue);
            if (MissionRecorder != none)
                MissionRecorder.Marker("route_tempo",
                    "unit=" $ Plan.BestUnit.ObjectID
                    @ "first_blue_clear=" $ string(Plan.bSelectedFirstBlue)
                    @ "goal_x=" $ Plan.BestRouteGoal.X
                    @ "goal_y=" $ Plan.BestRouteGoal.Y
                    @ "goal_z=" $ Plan.BestRouteGoal.Z
                    @ "memory_entries=" $ RouteTempo.CountVisits());
        }
        RecordMove(Plan.BestUnit, Plan.BestPath, Plan.bLeftWhileConcealed);
        if (SweepReserve != none && Plan.BestScore > 2.0)
            SweepReserve.NoteMove(Plan.PlayerRef.ObjectID, Plan.BestUnit.ObjectID, Plan.FocusHistoryIndex, DetonationCaptureFrame, Plan.BestPath);
    }
    if (Plan.bPostOpeningCheck && MissionRecorder != none)
        MissionRecorder.Marker("patrol_post_opening_cover",
            "unit=" $ Plan.BestUnit.ObjectID @ "move_selected=" $ string(Plan.bMove)
            @ "qualifies=" $ string(Plan.bPostOpeningCoverMove) @ "history=" $ Plan.FocusHistoryIndex);
    ++ActionsThisTurn;
    if (Plan.BestScore > 2.0)
        ++MeaningfulActionsThisTurn;
}

/** Always return true. A current combat review lets the recorder reuse
 * the native slot preview without affecting selection or activation.
 */
function bool TraceCandidateAction(XComGameState_Unit UnitState, string Kind,
    AvailableAction Action, int TargetIndex, float Score, optional APX_TargetAlternative Review)
{
    if (MissionRecorder != none && RecordCandidateScores)
        MissionRecorder.CandidateAction(UnitState, Kind, Action, TargetIndex, Score, Review);
    return true;
}

function bool TraceCandidateMove(XComGameState_Unit UnitState,
    const out array<TTile> Path, float Score)
{
    if (MissionRecorder != none && RecordCandidateScores)
        MissionRecorder.CandidateMove(UnitState, Path, Score);
    return true;
}

/** A proposed ordinary native blue or retained qualified budget prefix is
 * evidence only after the existing hard endpoint gate. No path query, ticket
 * creation or global score comparison. A soft return can still lose at 8.
 */
function bool HasQualifiedReloadBlue(XComGameState_Unit UnitState, bool bProposed,
    string PlannerName, const out array<TTile> Path, float MoveScore,
    int Routine, int Emergency, const out array<TTile> DeferredPath, float DeferredScore)
{
    if (UnitState == none || !bProposed || PlannerName != "mission" || Emergency > 0
        || UnitState.NumActionPoints('standard') != 2)
        return false;
    if (Routine > 0 && MoveScore > 2.0 && CanUseMove(UnitState, Path))
        return true;
    return DeferredPath.Length > 1 && DeferredScore > 2.0 && CanUseMove(UnitState, DeferredPath);
}

/** Restore the original first-in-unit combat tie priority without replacing
 * an equal-scoring earlier squad winner. A later planner of this same unit
 * ran while the conditional combat result was held back.
 */
static function bool WinsDelayedCombatComparison(float CandidateScore, float BestScore,
    float EntryBestScore, bool bSameUnit)
{
    return CandidateScore > BestScore
        || (bSameUnit && CandidateScore == BestScore && CandidateScore > EntryBestScore);
}

/** Check whether a previously visited tile has a newly available offensive use since concealment broke. */
static function bool IsPostRevealShotReturn(bool bVerifiedReposition, bool bDepartedConcealed, bool bConcealedNow)
{
    return bVerifiedReposition && bDepartedConcealed && !bConcealedNow;
}

/**
 * Permit fresh endpoints, proposal-specific emergencies and a post-reveal move-and-shot.
 * Only ChooseCompetitiveReposition supplies the verified blue route and projected shot gain.
 * On that exception, annotate its existing scan reason. The most recent visit takes precedence.
 */
function bool CanUseMove(XComGameState_Unit UnitState, const out array<TTile> Path,
    optional bool bEmergencyRevisit, optional bool bVerifiedReposition, optional out string ScanReason)
{
    local int Index;
    if (UnitState == none || Path.Length < 2)
        return false;
    if (bEmergencyRevisit)
        return true;
    for (Index = VisitedPositions.Length - 1; Index >= 0; --Index)
    {
        if (VisitedPositions[Index].UnitID == UnitState.ObjectID
            && VisitedPositions[Index].Tile == Path[Path.Length - 1])
        {
            if (!IsPostRevealShotReturn(bVerifiedReposition,
                VisitedPositions[Index].bLeftWhileConcealed, UnitState.IsConcealed()))
                return false;
            ScanReason = "post_reveal_move_and_shot_candidate";
            return true;
        }
    }
    return true;
}

/** Remember an accepted move's origin concealment and destination for this soldier in the current turn. */
function RecordMove(XComGameState_Unit UnitState, const out array<TTile> Path, bool bLeftWhileConcealed)
{
    local VisitedPosition Entry;
    Entry.UnitID = UnitState.ObjectID;
    Entry.Tile = Path[0];
    Entry.bLeftWhileConcealed = bLeftWhileConcealed;
    VisitedPositions.AddItem(Entry);
    Entry.Tile = Path[Path.Length - 1];
    Entry.bLeftWhileConcealed = false;
    VisitedPositions.AddItem(Entry);
}

simulated event Destroyed()
{
    if (MissionRecorder != none)
        MissionRecorder.Finish("controller_destroyed");
    if (AreaPlanner != none)
        AreaPlanner.Cleanup();
    ExplorationPlanner = none;
    AreaPlanner = none;
    if (RouteTempo != none)
        RouteTempo.Reset();
    RouteTempo = none;
    RoutineOverwatch = none;
    OwnedActionContext = none;
    OwnedHackScreen = none;
    MissionRecorder = none;
    DetonationHazards = none;
    DetonationCaptureHistory = none;
    DetonationCaptureFrame = none;
    RetainedDetonationMoves.Length = 0;
    SweepReserve = none;
    SweepProbeHistory = none;
    SweepProbeFrame = none;
    RescueHistory = none;
    RescueAnchor = none;
    CivilianProbeHistory = none;
    CivilianProbeFrame = none;
    RepeatRisk = none;
    super.Destroyed();
}

/** Reject a stale environmental choice before ownership or submission.
 * Replan on the next tick without this offer in the same frame. Ordinary
 * orders keep their existing gates, including the independent area solver.
 */
function bool CheckEnvironmentOrder(APX_EnvironmentTarget Options, XComGameState_Unit Soldier,
    out AvailableAction Order, int Slot, int HistoryIndex)
{
    local bool bApproved;
    local string Reason;

    bApproved = Options.Approve(Soldier, Order, Slot);
    Reason = Options.ChoiceReason();
    if (bApproved && Reason == "selected" && !CanUseAction(Soldier, Order, Slot))
    {
        bApproved = false;
        Reason = "submission_gate";
    }
    if (Reason != "" && MissionRecorder != none)
        MissionRecorder.NoteEnvironmentChoice(HistoryIndex, Reason);
    if (!bApproved)
    {
        RejectedEnvironmentFrame = HistoryIndex + 1;
        UntilDecision = FMax(0.25, DecisionInterval);
    }
    return bApproved;
}

/** Verify ownership, evacuation/Overwatch policy, native availability and per-target submission budget. */
function bool CanUseAction(XComGameState_Unit UnitState, AvailableAction Action, int TargetIndex)
{
    local XComGameState_Ability Ability;
    local int TargetID, Index;

    // Defensive ownership gate: an entry is usable only by its real owner.
    // Native rules-cache entries normally satisfy this already. Do not infer
    // an ability from class/template names or grant it to another soldier.
    if (UnitState == none || `XCOMHISTORY == none
        || Action.AvailableCode != 'AA_Success')
        return false;
    Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(
        Action.AbilityObjectRef.ObjectID));
    if (Ability == none || Ability.OwnerStateObject.ObjectID != UnitState.ObjectID)
        return false;
    // Revalidate the verified Commander Sweep veto only. Other missions
    // retain their previous native action eligibility.
    if (Ability.GetMyTemplateName() == 'Evac'
        && class'APX_MissionPlanner'.static.IsRequiredSweepEvacuationBlocked(UnitState))
        return false;
    if (!bSquadOverwatchSafe
        && class'APX_CombatPlanner'.default.OverwatchAbilities.Find(Ability.GetMyTemplateName()) != INDEX_NONE)
        return false;

    if (TargetIndex != INDEX_NONE)
    {
        if (TargetIndex < 0 || TargetIndex >= Action.AvailableTargets.Length)
            return false;
        TargetID = Action.AvailableTargets[TargetIndex].PrimaryTarget.ObjectID;
    }
    for (Index = 0; Index < ActionUses.Length; ++Index)
    {
        // A free door action must not invite another soldier to undo it in the same turn.
        if (TargetID > 0 && ActionUses[Index].TargetID == TargetID && Ability.GetMyTemplateName() == 'Interact_OpenDoor')
            return false;
        if (ActionUses[Index].UnitID == UnitState.ObjectID
            && ActionUses[Index].AbilityID == Action.AbilityObjectRef.ObjectID
            && ActionUses[Index].TargetID == TargetID)
            return ActionUses[Index].Count < Max(1, MaxSameActionPerTurn);
    }
    return true;
}

function RecordAction(XComGameState_Unit UnitState, AvailableAction Action, int TargetIndex)
{
    local ActionUse Entry;
    local int Index;
    Entry.UnitID = UnitState.ObjectID;
    Entry.AbilityID = Action.AbilityObjectRef.ObjectID;
    if (TargetIndex != INDEX_NONE)
        Entry.TargetID = Action.AvailableTargets[TargetIndex].PrimaryTarget.ObjectID;
    for (Index = 0; Index < ActionUses.Length; ++Index)
    {
        if (ActionUses[Index].UnitID == Entry.UnitID
            && ActionUses[Index].AbilityID == Entry.AbilityID
            && ActionUses[Index].TargetID == Entry.TargetID)
        {
            ++ActionUses[Index].Count;
            return;
        }
    }
    Entry.Count = 1;
    ActionUses.AddItem(Entry);
}

defaultproperties
{
    bEnabled=false
    bAlwaysTick=true
    bHidden=true
    bCollideActors=false
    bBlockActors=false
    RemoteRole=ROLE_None
}

/** Log the exact candidate route when a higher priority disabled its
 * optional contact map. A different route cannot inherit the explanation.
 */
private function string SkippedField(XComGameState_Unit Soldier, const out array<TTile> Path,
    string Planner, int HistoryIndex, bool bPatrol, bool bPriority)
{
    local TTile EndTile;

    EndTile = Path[Path.Length - 1];
    return "unit=" $ Soldier.ObjectID @ "history=" $ HistoryIndex
        @ "tile=" $ EndTile.X $ "," $ EndTile.Y $ "," $ EndTile.Z @ "planner=" $ Planner
        @ "intel=" $ string(class'APX_FullIntel'.default.EnableFullIntel)
        @ "patrol=" $ string(bPatrol) @ "priority=" $ string(bPriority)
        @ "hazard=" $ string(HasAmbushStationaryHazard(Soldier))
        @ "deadline=" $ string(class'APX_MissionPlanner'.static.HasActiveMissionDeadline())
        @ "evac=" $ string(class'APX_MissionPlanner'.static.ShouldEvacuate(Soldier))
        @ "bleeding=" $ string(class'APX_MissionPlanner'.static.HasBleedingSquadmate(Soldier))
        @ "route=" $ class'APX_MissionRecorder'.static.RouteTiles(Path);
}
