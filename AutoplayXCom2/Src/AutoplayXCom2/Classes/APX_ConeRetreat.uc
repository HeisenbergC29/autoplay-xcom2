/** One final comparison for the squad's winning stationary shot. It can
 * recommend the same soldier's previously qualified route, never submit it.
 * All references expire at the end of the current controller decision.
 */
class APX_ConeRetreat extends Object
    dependson(X2GameRuleset, XComGameState_Ability, X2TacticalGameRulesetDataStructures, XComWorldData);

var private XComGameState_Unit Soldier;
var private int ShotID;
var private XComGameState_Ability WeaponAction;
var private APX_ConeReplies Here, Away;
var private APX_ShotOffers PricedShot;
var private ShotBreakdown PricedTable;
var privatewrite bool bSupportWindow;
var private APX_ConeTerrain HereTerrain, AwayTerrain;
var private array<StateObjectReference> Visible;
var private int DecisionIndex, TargetID, ItemID, ShotAP, MoveAP, MissKill;
var private int SurvivingLow, SurvivingHigh;
var private int OtherSource, OtherLoss;
var private float ShotKill, MoveCost;
var private name ShotName;
var privatewrite string Reason;
var private string Detail;
var private string Priorities;
var privatewrite array<TTile> Path;
var privatewrite float MoveScore;
var privatewrite bool bCompared;
var private bool bRanged, bChainOnly;
var private int ExitProbes;
var private string FirstVeto;

/** Preserve special rescues and linked kills, and decline the comparison
 * when the current legal shot could retain an action, including a free one.
 */
private function bool SupportedShot(XComGameState_Ability Ability, XComGameState_Unit Target)
{
    local int Released, Linked;

    if (Ability == none || Target == none || Target.bRemoved || Target.GetMyTemplate() == none
        || !class'APX_CombatPlanner'.static.IsVisibleHostile(Soldier, Target, Visible)
        || Ability.GetMyTemplate() == none || Ability.bRemoved
        || Ability.OwnerStateObject.ObjectID != Soldier.ObjectID)
        return false;
    if (ShotName != 'StandardShot' && ShotName != 'PistolStandardShot' && ShotName != 'SniperStandardFire')
        return false;
    if (!class'APX_ShotOffers'.static.EndsAction(Soldier, Ability)
        || class'APX_ActionEconomy'.static.HasVisibleRulerReaction(Soldier, Visible)
        || class'APX_CombatPlanner'.static.ReadBindReleaseThreshold(Soldier, Target) > 0)
        return false;
    class'APX_CombatPlanner'.static.GetKnownSourceBenefits(Soldier, Target, Released, Linked);
    return Released == 0 && Linked == 0;
}

/** One bounded preview of the actual winning slot. Kill includes crit,
 * graze and lethal stock misses. MissKill is the lethal miss percentage
 * already included in that fraction. Regeneration cannot revive the dead.
 */
private function bool ReadShot(const out AvailableAction Action, int Slot, optional int KnownLiving)
{
    local XComGameState_Unit Target;
    local APX_ShotOffers Shots;
    local GameRulesCache_Unit Cache;
    local AvailableTarget ShotTarget;
    local ShotBreakdown Breakdown;
    local WeaponDamageValue Low, High;
    local int Chance, AllowsShield;
    local float Armor;

    Target = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(TargetID));
    Reason = "protected_or_unsupported";
    if (!SupportedShot(WeaponAction, Target) || !`TACTICALRULES.GetGameRulesCache_Unit(Soldier.GetReference(), Cache))
        return false;
    ShotAP = Soldier.ActionPoints.Length;
    Shots = new class'APX_ShotOffers';
    Shots.BeginStandard(Soldier, WeaponAction, Cache, DecisionIndex, -1, true, KnownLiving);
    // Keep one addressable target for the preview and the const out pricing input.
    ShotTarget = Action.AvailableTargets[Slot];
    Chance = WeaponAction.GetShotBreakdown(ShotTarget, Breakdown);
    WeaponAction.GetDamagePreview(ShotTarget.PrimaryTarget, Low, High, AllowsShield);
    Armor = Target.GetArmorMitigationForUnitFlag();
    Reason = "unpriced";
    if (!Shots.PriceStandard(Soldier, WeaponAction, Target, ShotTarget, Breakdown,
        Chance, Low, High, AllowsShield, Armor))
    {
        Detail = Repl(Shots.StandardFields, "|shot_gate=", "");
        return false;
    }
    PricedShot = Shots;
    PricedTable = Breakdown;
    ShotKill = Shots.StandardKill;
    MissKill = Shots.StandardBindMiss(FCeil(Target.GetCurrentStat(eStat_HP)), Armor);
    return ShotKill >= 0.0 && ShotKill <= 1.0;
}

/** Read a second qualified slot on a fresh instance. The caller has
 * checked its cache, owner and repeat budget in the original decision.
 */
private function bool PriceSibling(APX_ConeVolley Row, APX_ConeRetreat Origin)
{
    Soldier = Row.Actor;
    WeaponAction = Row.Ability;
    ShotName = WeaponAction.GetMyTemplateName();
    TargetID = Row.Enemy.ObjectID;
    DecisionIndex = Origin.DecisionIndex;
    Visible = Origin.Visible;
    return ReadShot(Row.Action, Row.Slot, Origin.PricedShot.StandardLiving)
        && PricedShot.ExportConeShot(Row, PricedTable);
}

/** Reuse the winner preview. Preserve each supported sibling's distinct
 * table and leave the original shot, terrain and diagnostic untouched.
 */
function bool ExportShot(APX_ConeVolley Row)
{
    local APX_ConeRetreat Reader;

    if (!bSupportWindow || Row == none || !Here.Matches(Soldier, Soldier.TileLocation)
        || Here.PositionFor(Row.Enemy.ObjectID) <= 0)
        return false;
    if (Row.Actor == Soldier && Row.Ability == WeaponAction && Row.Enemy.ObjectID == TargetID)
        return PricedShot.ExportConeShot(Row, PricedTable);
    Reader = new class'APX_ConeRetreat';
    return Reader.PriceSibling(Row, self);
}

/** Reuse the winner's already calculated surviving upper bound. Only
 * the other contact can require a second subset calculation.
 */
function int RemainingAfter(int SourceID)
{
    if (!bSupportWindow || !Here.Matches(Soldier, Soldier.TileLocation))
        return -1;
    if (SourceID == TargetID)
        return SurvivingHigh;
    if (OtherSource == 0 && Here.PositionFor(SourceID) > 0)
    {
        OtherSource = SourceID;
        OtherLoss = Here.LossWithout(SourceID, true);
    }
    if (OtherSource == SourceID && SourceID > 0)
        return OtherLoss;
    return -1;
}

/** Compare the credible best result of the shot with the ordinary lower
 * reply bound. A kill removes only that ID. A surviving target can still
 * reply even with one HP. A marginal finisher may yield to a blue escape
 * only when even the low damage on survival would be lethal.
 */
private function bool StillLethal()
{
    local int Health;

    Health = int(Soldier.GetCurrentStat(eStat_HP));
    SurvivingLow = Here.LossWithout(TargetID, false);
    SurvivingHigh = Here.LossWithout(TargetID, true);
    Reason = "shot_may_save";
    if (SurvivingLow < 0 || SurvivingHigh < SurvivingLow)
    {
        Reason = "unknown_subset";
        return false;
    }
    return (Here.LossLow >= Health || (Here.LossHigh >= Health && ShotKill == 0.0))
        && (ShotKill == 0.0 || SurvivingLow >= Health
            || (ShotAP >= 2 && ShotKill <= 0.15 && Here.LossLow >= Health));
}

/** Also price a nonlethal shot on a platform at risk of collapse.
 * A missing origin path cannot certify an exit. Only a fresh, independent
 * upper bound on every melee reach may replace missing geometry at the exit.
 */
private function bool ChainOrigin(const out AvailableAction Action, int Slot)
{
    local array<TTile> Allies;
    local float Exposure;

    if (!Here.Matches(Soldier, Soldier.TileLocation)
        || !class'APX_ChainRisk'.static.Threatened(Soldier, TargetID, Visible))
        return false;
    class'APX_MissionPlanner'.static.CollectRallyPositions(Soldier, Allies);
    Exposure = class'APX_ChainRisk'.static.Exposure(Soldier, Soldier.TileLocation, Allies);
    if (Exposure < 24.0)
        return false;
    if (!ReadShot(Action, Slot) || ShotKill > 0.0)
        return false;
    bCompared = true;
    bChainOnly = true;
    return true;
}

/** Include one confirmed critical threat even without a second attacker.
 * Decline before paying for the route if even one shot branch could
 * remove the lethal threshold. All losses are capped at current HP.
 */
private function bool ReadOrigin(const out AvailableAction Action, int Slot,
    APX_ExplosiveCoverKnowledge Snapshot, out int RemainingCover)
{
    Here = new class'APX_ConeReplies';
    Reason = "unknown_origin";
    if (!Here.Evaluate(Soldier, DecisionIndex, Visible, Soldier.TileLocation) || Here.Missing > 0)
    {
        Detail = Here.DescribeRefusal();
        return ChainOrigin(Action, Slot);
    }
    Reason = "below_threshold";
    if (Here.Threat() < 1 || (Here.Standing + Here.Approaching < 2
        && (Here.PositionFor(TargetID) <= 0 || (Here.RawHigh <= Here.OrdinaryHigh && Here.Threat() < 2))))
        return ChainOrigin(Action, Slot);
    bCompared = true;
    if (!ReadShot(Action, Slot) || !StillLethal())
        return false;
    Reason = "origin_terrain";
    HereTerrain = new class'APX_ConeTerrain';
    if (!HereTerrain.Evaluate(Soldier, Soldier.TileLocation, Here, Snapshot, RemainingCover))
    {
        HereTerrain = none;
        return false;
    }
    if (HereTerrain.Missing > 0 || HereTerrain.FloorKind < 0 || HereTerrain.PossibleBlastID < 0)
        return false;
    // A possible lethal pair needs additional evidence of environmental
    // exposure and a shot unable to remove an attacker (StillLethal).
    if (Here.Threat() == 1 && Here.RawHigh == Here.OrdinaryHigh && !HereTerrain.bExposedFloor && !HereTerrain.bReadyBlast
        && HereTerrain.PossibleBlastID == 0)
    {
        Reason = "possible_only";
        return false;
    }
    return true;
}

/** Keep an absent proposal separate from a known movement veto. The
 * controller retained only normal combat routes above its action floor.
 */
private function bool ReadMove(APX_AidTiming Routes)
{
    Reason = "no_offer";
    if (Routes == none || !Routes.ReadRetainedMove(Soldier.ObjectID, Path, MoveScore))
    {
        if (class'APX_AidTiming'.static.MoveRejected(Soldier))
            Reason = "move_unavailable";
        return false;
    }
    Reason = "route_shape";
    return Path.Length >= 2 && Path.Length <= 32 && Path[0] == Soldier.TileLocation
        && Path[Path.Length - 1] != Soldier.TileLocation && MoveScore > 2.0;
}

/** Use the exact native route and shared cost, AP, hazard and scenery
 * checks. Ready blast boxes and occupation also veto intermediate tiles.
 */
private function bool VerifyRoute(APX_Controller Driver, APX_ExplosiveCoverKnowledge Snapshot,
    out int RemainingConcealment, out int RemainingCover)
{
    local float ExtraRisk;
    local int Step;
    local array<TTile> Bounds;
    local TTile CheckedTile;

    Reason = "route_blocked";
    if (!Driver.CanUseMove(Soldier, Path)
        || !class'APX_ExplosiveCoverKnowledge'.static.ReadExitBounds(Soldier, Snapshot, Bounds))
        return false;
    if (!Driver.VerifyRetainedDetonationPath(Soldier, Path, RemainingConcealment, RemainingCover,
        MoveAP, MoveCost, ExtraRisk, Reason, Snapshot, Detail))
        return false;
    Reason = "route_cost_or_risk";
    if (!(MoveCost > 0.0 && ExtraRisk == 0.0) || MoveAP < 1 || MoveAP > ShotAP
        || (ShotKill > 0.0 && SurvivingLow < Soldier.GetCurrentStat(eStat_HP) && MoveAP >= ShotAP))
        return false;
    for (Step = 1; Step < Path.Length; ++Step)
    {
        Reason = "occupied_or_blast";
        // The native occupancy queries bind their first argument by reference.
        CheckedTile = Path[Step];
        if (`XWORLD.AreOtherUnitsOnTile(CheckedTile, Soldier) || `XWORLD.IsTileBlockedByUnitFlag(CheckedTile, Soldier)
            || class'APX_ExplosiveCoverKnowledge'.static.IsInReadyExplosionBounds(CheckedTile, Bounds))
            return false;
    }
    return true;
}

/** Apply the same vetoes to retained and newly proposed paths. Budgets
 * are shared across attempts and no path can override an active hazard.
 */
private function bool SafeExit(APX_Controller Driver, APX_ExplosiveCoverKnowledge Snapshot,
    const out array<StateObjectReference> Known, bool bComplete,
    out int Concealment, out int Cover, out int Detectors, out int Tiles, out int LOS)
{
    Away = none;
    AwayTerrain = none;
    bRanged = false;
    Detail = "";
    return VerifyRoute(Driver, Snapshot, Concealment, Cover) && CheckRanged()
        && CheckContacts(Known, bComplete, Detectors, Tiles, LOS) && ReadExit(Snapshot, Cover);
}

/** For a lethal reply from the target of a poor finisher, try two
 * diverse blue exits. A stale frame, failed dispatch or changed path ends
 * the comparison. The score is a survival preference, not projected fire.
 */
private function bool TryAlternatives(APX_Controller Driver, APX_ExplosiveCoverKnowledge Snapshot,
    const out array<StateObjectReference> Known, bool bComplete,
    out int Concealment, out int Cover, out int Detectors, out int Tiles, out int LOS)
{
    local APX_ConeEscape Escape;

    if (ShotKill > 0.15 || ShotAP < 2 || !bComplete || Here.Threat() < 1
        || (Here.RawHigh <= Here.OrdinaryHigh && Here.Standing + Here.Approaching != 1) || Here.PositionFor(TargetID) <= 0
        || Reason == "no_offer" || Reason == "move_unavailable" || Reason == "route_shape"
        || Reason == "retained_exit_native_path_rejected"
        || class'APX_AidTiming'.static.MoveRejected(Soldier))
        return false;
    Escape = new class'APX_ConeEscape';
    if (!Escape.Begin(Soldier, TargetID, DecisionIndex, Path))
        return false;
    FirstVeto = Reason $ "." $ Detail;
    while (ExitProbes < 2 && Cover > 0 && Driver.IsCurrentAidDecision(DecisionIndex))
    {
        ++ExitProbes;
        Reason = "alternate_path_unavailable";
        if (!Escape.BuildNext(Path))
            continue;
        if (SafeExit(Driver, Snapshot, Known, bComplete, Concealment, Cover, Detectors, Tiles, LOS)
            && MoveAP == 1 && Here.Matches(Soldier, Soldier.TileLocation))
        {
            MoveScore = 3.0;
            return true;
        }
    }
    return false;
}

/** A reduction in melee pressure cannot pay for increased ranged exposure
 * or an observed armed reaction. Keep each known ranged lane independent.
 */
private function bool CheckRanged()
{
    local APX_LastSoldier Route;
    local XComGameState_Unit Enemy;
    local array<StateObjectReference> Ranged;
    local array<int> Lanes;
    local array<float> Reaches, Weights;
    local StateObjectReference Ref;
    local float StartRisk, Risk;
    local int Step;

    Reason = "other_threat";
    foreach Visible(Ref)
    {
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
        if (Enemy == none || Enemy.GetMyTemplate() == none || Enemy.bRemoved || Enemy.bRemovedFromPlay
            || !class'APX_CombatPlanner'.static.IsVisibleHostile(Soldier, Enemy, Visible))
            return false;
        if (!Enemy.IsMeleeOnly() && Lanes.Find(Ref.ObjectID) == INDEX_NONE)
        {
            Lanes.AddItem(Ref.ObjectID);
            Ranged.AddItem(Ref);
        }
    }
    if (Ranged.Length == 0)
        return true;
    bRanged = true;
    if (class'APX_AidTiming'.static.SawArm(Soldier.GetAssociatedPlayerID(), DecisionIndex, Lanes))
        return false;
    Route = new class'APX_LastSoldier';
    Route.Path = Path;
    class'APX_MissionPlanner'.static.GetMeleeThreatReaches(Soldier, Ranged, Reaches);
    class'APX_MissionPlanner'.static.GetThreatWeights(Soldier, Ranged, Weights);
    StartRisk = Route.StepExposure(Soldier, 0, Ranged, Reaches, Weights);
    for (Step = 1; Step < Path.Length; ++Step)
    {
        Risk = Route.StepExposure(Soldier, Step, Ranged, Reaches, Weights);
        if (!(Risk >= 0.0 && Risk <= StartRisk))
            return false;
    }
    return true;
}

/** Test only contacts outside the already visible set. A current foe in
 * LOS must not mask a newly exposed group behind it. Unknown is a veto.
 */
private function bool CheckContacts(const out array<StateObjectReference> Known, bool bComplete,
    out int Detectors, out int Tiles, out int LOS)
{
    local array<StateObjectReference> Others, EmptyObjects;
    local StateObjectReference Ref;
    local int Status;

    Reason = "contact_unknown";
    if (!bComplete || Known.Length > 64)
        return false;
    foreach Known(Ref)
    {
        if (Visible.Find('ObjectID', Ref.ObjectID) == INDEX_NONE)
            Others.AddItem(Ref);
    }
    // The mover is revealed. Interactive detectors apply only to concealed units.
    Status = class'APX_ContactEnvelope'.static.AssessRoute(Soldier, Path, Others, EmptyObjects,
        bComplete, "snapshot", 0, Detectors, Tiles, LOS, Detail, true);
    if (Status > 0)
        Reason = "new_contact";
    return Status == 0;
}

/** Compare a verified path against the entire reach bound after the
 * ordinary occupation, ready blast, ranged and second-contact gates.
 */
private function bool ChainExit(TTile EndTile, APX_ExplosiveCoverKnowledge Snapshot)
{
    local array<TTile> Allies;

    Reason = "chain_exit_unresolved";
    if (MoveAP >= ShotAP || !class'APX_ChainRisk'.static.OutsideReach(EndTile, Visible)
        || class'APX_ExplosiveCoverKnowledge'.static.PossibleBlastSource(Soldier, EndTile, Snapshot) != 0)
        return false;
    class'APX_MissionPlanner'.static.CollectRallyPositions(Soldier, Allies);
    return class'APX_ChainRisk'.static.Exposure(Soldier, EndTile, Allies) == 0.0;
}

/** Require a nonlethal upper endpoint and no new source. Unknown geometry,
 * a threatened destructible landing or unresolved blasts never earn relief.
 */
private function bool ReadExit(APX_ExplosiveCoverKnowledge Snapshot, out int RemainingCover)
{
    local TTile EndTile;
    local StateObjectReference Ref;

    EndTile = Path[Path.Length - 1];
    if (bChainOnly)
        return ChainExit(EndTile, Snapshot);
    Away = new class'APX_ConeReplies';
    Reason = "unknown_exit";
    if (!Away.Evaluate(Soldier, DecisionIndex, Visible, EndTile, Here) || Away.Missing > 0)
    {
        Detail = Away.DescribeRefusal();
        return false;
    }
    AwayTerrain = new class'APX_ConeTerrain';
    Reason = "exit_terrain";
    if (!AwayTerrain.Evaluate(Soldier, EndTile, Away, Snapshot, RemainingCover))
    {
        AwayTerrain = none;
        return false;
    }
    if (AwayTerrain.Missing > 0 || AwayTerrain.FloorKind < 0
        || (bRanged && AwayTerrain.bExposedCover)
        || (AwayTerrain.FloorKind == 1 && (AwayTerrain.FloorID <= 0 || AwayTerrain.bExposedFloor))
        || AwayTerrain.bReadyBlast || AwayTerrain.PossibleBlastID != 0)
        return false;
    Reason = "reply_remains";
    if (Away.Threat() != 0)
        return false;
    foreach Visible(Ref)
    {
        if (Away.PositionFor(Ref.ObjectID) > 0 && Here.PositionFor(Ref.ObjectID) <= 0)
            return false;
    }
    return true;
}

/** Keep concurrent controller constraints on this one comparison. A ranged
 * target guides ranking but has no reservation on the shooter's action.
 * The mission deadline, evacuation and bleeding checks still run in Compare.
 */
function bool CapturePriorities(bool bObjective, bool bHeal, bool bCivilian,
    bool bPatrol, bool bStaging, bool bMeleeFocus, bool bStrike, bool bRangedFocus, bool bBlast)
{
    Priorities = "objective=" $ bObjective @ "heal=" $ bHeal @ "civilian=" $ bCivilian
        @ "patrol=" $ bPatrol @ "staging=" $ bStaging @ "melee_focus=" $ bMeleeFocus
        @ "strike=" $ bStrike @ "ranged_focus=" $ bRangedFocus @ "blast=" $ bBlast;
    return bObjective || bHeal || bCivilian || bPatrol || bStaging || bMeleeFocus || bStrike || bBlast;
}

/** Enter only for a winning ordinary shot. One comparison and at most
 * two additional exits for a critical threat, up to eight visible contacts. All work shares controller
 * budgets. False keeps the existing order subject to final revalidation.
 */
function bool Compare(APX_Controller Driver, XComGameState_Unit UnitState, int HistoryIndex,
    const out AvailableAction Action, int Slot, const out array<StateObjectReference> Enemies,
    APX_AidTiming Routes, APX_ExplosiveCoverKnowledge Snapshot, bool bUrgent,
    const out array<StateObjectReference> Known, bool bComplete,
    out int RemainingConcealment, out int RemainingCover, out int Detectors, out int Tiles, out int LOS)
{
    if (Soldier != none || Driver == none || UnitState == none || Enemies.Length < 1 || Enemies.Length > 8)
        return false;
    Soldier = UnitState;
    DecisionIndex = HistoryIndex;
    Visible = Enemies;
    ShotKill = -1.0;
    MissKill = -1;
    SurvivingLow = -1;
    SurvivingHigh = -1;
    Reason = "unknown_order";
    if (!class'APX_LastSoldier'.static.IsShotCandidate(Soldier, Action, Slot, Visible))
        return false;
    ShotID = Action.AbilityObjectRef.ObjectID;
    WeaponAction = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(ShotID));
    if (WeaponAction == none || ShotID <= 0 || WeaponAction.ObjectID != ShotID)
        return false;
    ShotName = WeaponAction.GetMyTemplateName();
    ItemID = WeaponAction.SourceWeapon.ObjectID;
    TargetID = Action.AvailableTargets[Slot].PrimaryTarget.ObjectID;
    Reason = class'APX_LastSoldier'.static.PriorityReason(Soldier, bUrgent);
    if (Reason != "clear")
        return false;
    Reason = "unsupported_order";
    if (!Soldier.IsAbleToAct() || Soldier.IsConcealed() || class'APX_LastSoldier'.static.IsAlone(Soldier)
        || Soldier.ReserveActionPoints.Length > 0
        || !Driver.CanUseAction(Soldier, Action, Slot) || !Driver.IsCurrentAidDecision(DecisionIndex))
        return false;
    if (!ReadOrigin(Action, Slot, Snapshot, RemainingCover))
        return false;
    bSupportWindow = !bChainOnly && Here.Standing + Here.Approaching == 2 && Here.PositionFor(TargetID) > 0;
    if (!ReadMove(Routes) || !SafeExit(Driver, Snapshot, Known, bComplete,
        RemainingConcealment, RemainingCover, Detectors, Tiles, LOS))
    {
        if (!TryAlternatives(Driver, Snapshot, Known, bComplete,
            RemainingConcealment, RemainingCover, Detectors, Tiles, LOS))
            return false;
    }
    Reason = "stale";
    if (!Driver.IsCurrentAidDecision(DecisionIndex) || !Here.Matches(Soldier, Soldier.TileLocation))
        return false;
    Reason = "retreat";
    bSupportWindow = false;
    return true;
}

/** Emit unique contact IDs with their #514 position codes and the clipped
 * ordinary loss interval. A missing comparison has no numeric verdict.
 */
private function string ReplyFields(APX_ConeReplies Scan)
{
    local StateObjectReference Ref;
    local array<int> Seen;
    local string Result;

    if (Scan == none || Scan.Threat() < 0)
        return "unknown";
    Result = string(Scan.LossLow) $ "-" $ Scan.LossHigh;
    foreach Visible(Ref)
    {
        if (Seen.Find(Ref.ObjectID) != INDEX_NONE || Scan.PositionFor(Ref.ObjectID) < 0)
            continue;
        Seen.AddItem(Ref.ObjectID);
        Result = Result $ "/" $ Ref.ObjectID $ "." $ Scan.PositionFor(Ref.ObjectID);
    }
    return Result;
}

/** Emit raw landed bounds independently of HP clipping. A possible
 * critical is an upper scenario with unknown probability. A miss does
 * zero direct unit damage for this supported family.
 */
private function string ConeBounds()
{
    if (Here == none || Here.Threat() < 0 || Here.RawLow <= 0)
        return "raw_cone=unknown";
    return "raw_cone=" $ Here.RawLow $ "-" $ Here.OrdinaryHigh
        $ "/" $ Here.CriticalLow $ "-" $ Here.RawHigh $ "/0";
}

/** Preserve positive floor, cover, blast and world-hit observations apart
 * from the unit interval. The fields never represent a simulated collapse.
 */
private function string TerrainFields(APX_ConeTerrain Terrain)
{
    if (Terrain == none || Terrain.PossibleBlastID == -2)
        return "unknown";
    return string(Terrain.FloorKind) $ "/" $ Terrain.FloorID $ "/" $ Terrain.LowerZ
        $ "/" $ int(Terrain.bExposedFloor) $ "/" $ int(Terrain.bExposedCover)
        $ "/" $ int(Terrain.bReadyBlast) $ "/" $ Terrain.PossibleBlastID
        $ "/" $ Terrain.MaxOnHit $ "/" $ Terrain.MaxOnMiss;
}

/** Freeze the pre-order comparison. The normal chosen/result events
 * independently identify the accepted order and its actual outcome.
 */
function string Describe(float ShotScore)
{
    local TTile EndTile;
    local string Destination;

    Destination = "-";
    if (Path.Length > 1)
    {
        EndTile = Path[Path.Length - 1];
        Destination = string(EndTile.X) $ "/" $ EndTile.Y $ "/" $ EndTile.Z;
    }
    return "unit=" $ Soldier.ObjectID @ "history=" $ DecisionIndex @ "reason=" $ Reason
        @ "shot=" $ ShotName @ "item=" $ ItemID @ "target=" $ TargetID @ "ability_id=" $ ShotID
        @ "hp=" $ Soldier.GetCurrentStat(eStat_HP)
        @ "origin=" $ Soldier.TileLocation.X $ "/" $ Soldier.TileLocation.Y $ "/" $ Soldier.TileLocation.Z
        @ "destination=" $ Destination @ "shot_ap=" $ ShotAP @ "move_ap=" $ MoveAP @ "cost=" $ MoveCost
        @ "shot_score=" $ ShotScore @ "move_score=" $ MoveScore @ "kill=" $ ShotKill
        @ "miss_kill_pct=" $ MissKill @ "on_survival=" $ ReplyFields(Here)
        @ "on_kill=" $ SurvivingLow $ "/" $ SurvivingHigh @ "after_move=" $ ReplyFields(Away)
        @ "terrain_here=" $ TerrainFields(HereTerrain) @ "terrain_away=" $ TerrainFields(AwayTerrain)
        @ "alternate_probes=" $ ExitProbes @ "first_veto=" $ FirstVeto @ ConeBounds()
        @ Priorities @ "chain_only=" $ string(bChainOnly) @ "detail=" $ Detail;
}
