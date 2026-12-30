// Public world-tile hazards are distinct from statuses already on a soldier.
// These helpers never query poison in fog or inspect an unseen enemy source.
class APX_HazardKnowledge extends Object;

/** A witnessed pending delayed field, not a damage-membership mask.
 * A true read means a current active center is established; GeometryStatus -1
 * means unit damage membership (including Z/footprints) is unverified.
 * The optional native tile preview has its own frame and confidence.
 */
struct PendingDetonationField
{
    var int SourceID;
    var int EffectID;
    var int Stage2ID;
    var TTile Center;
    var float NominalRadiusMeters;
    var float CoveragePercentage;
    var int GeometryStatus;
    var array<TTile> PreviewTiles;
    var XComGameStateHistory PreviewHistory;
    var XComWorldData PreviewWorld;
    var XComGameState PreviewFrame;
    var int PreviewHistoryIndex;
    var int PreviewMinZ;
    var int PreviewMaxZ;
};

/** Recorder-only witness. The source is needed for an exact match and never leaves this reader. */
struct RecordedDetonation
{
    var PendingDetonationField Field;
    var array<StateObjectReference> Probes;
    var int ObservedAt;
    var XComGameState RemovalFrame;
    var bool bResolved;
};

/** Public marks already observed in this recording session. */
var private array<RecordedDetonation> RecordedDetonations;
var private bool bRecordedWitnessBudget;

/** Per-decision view of the visible fields supported by this reader. */
var private array<PendingDetonationField> DecisionFields;
var private int DecisionOwner;
var private bool bDecisionCoverageComplete, bDecisionPinions;
var private APX_PinionsKnowledge PinionsWitness;

/** Capture currently supported fields from public visible hostiles. Inspect
 * at most 128 references and 32 distinct sources, with two native previews.
 * False means there is no witnessed center to compare this decision.
 */
function bool CaptureDecisionDetonations(int PlayerID,
    const out array<StateObjectReference> VisibleEnemies)
{
    local PendingDetonationField Field;
    local XComGameState_Unit Source;
    local array<int> SeenSources;
    local int Index, SourceID, RemainingQueries;

    DecisionFields.Length = 0;
    bDecisionCoverageComplete = VisibleEnemies.Length <= 128;
    RemainingQueries = 2;
    for (Index = 0; Index < Min(128, VisibleEnemies.Length); ++Index)
    {
        SourceID = VisibleEnemies[Index].ObjectID;
        if (SeenSources.Find(SourceID) != INDEX_NONE)
            continue;
        if (SeenSources.Length == 32)
        {
            bDecisionCoverageComplete = false;
            break;
        }
        SeenSources.AddItem(SourceID);
        Source = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(SourceID));
        if (ReadPendingDetonation(PlayerID, Source, Field, RemainingQueries))
        {
            if (DecisionFields.Length == 2)
            {
                bDecisionCoverageComplete = false;
                break;
            }
            DecisionFields.AddItem(Field);
        }
    }
    return DecisionFields.Length > 0;
}

/** Rebind an already observed delayed mark by exact game object IDs.
 * A persistent delay can outlive its caster. Never reuse old preview tiles.
 * Removal, a changed center or a different history invalidates this witness.
 */
private static function bool RefreshDelay(out PendingDetonationField Field, out int Queries)
{
    local XComGameStateHistory History;
    local XComGameState_Effect ActiveDelay;
    local XComGameState_Ability Second;
    local X2Effect_DelayedAbilityActivation Delay;
    local X2AbilityMultiTarget_Radius Radius;
    local vector Location;
    local int FrameIndex;

    History = `XCOMHISTORY;
    if (History == none || History != Field.PreviewHistory || `XWORLD == none
        || `XWORLD != Field.PreviewWorld || Field.PreviewFrame == none || Field.PreviewHistoryIndex < 0
        || History.GetCurrentHistoryIndex() < Field.PreviewHistoryIndex
        || History.GetGameStateFromHistory(Field.PreviewHistoryIndex) != Field.PreviewFrame)
        return false;
    FrameIndex = History.GetCurrentHistoryIndex();
    ActiveDelay = XComGameState_Effect(History.GetGameStateForObjectID(Field.EffectID));
    Second = XComGameState_Ability(History.GetGameStateForObjectID(Field.Stage2ID));
    if (ActiveDelay == none || ActiveDelay.bRemoved || ActiveDelay.ObjectID != Field.EffectID || ActiveDelay.iTurnsRemaining != 1
        || ActiveDelay.ApplyEffectParameters.SourceStateObjectRef.ObjectID != Field.SourceID
        || ActiveDelay.ApplyEffectParameters.TargetStateObjectRef.ObjectID != Field.SourceID
        || ActiveDelay.ApplyEffectParameters.AbilityInputContext.TargetLocations.Length != 1
        || Second == none || Second.bRemoved || Second.ObjectID != Field.Stage2ID
        || Second.OwnerStateObject.ObjectID != Field.SourceID || Second.ValidActivationTiles.Length != 1
        || Second.ValidActivationTiles[0] != Field.Center)
        return false;
    Location = ActiveDelay.ApplyEffectParameters.AbilityInputContext.TargetLocations[0];
    Delay = X2Effect_DelayedAbilityActivation(ActiveDelay.GetX2Effect());
    if (Delay == none || Delay.bRemoveWhenSourceDies
        || `XWORLD.GetTileCoordinatesFromPosition(Location) != Field.Center)
        return false;
    Radius = ReadDetonationRadius(Second.GetMyTemplate(), Delay.TriggerEventName);
    if (Radius == none)
        return false;
    return ReadDetonationPreview(History, `XWORLD, Second, Radius, FrameIndex, Field, Queries);
}

/** Combine at most two observed fields, excluding duplicates and stale owners.
 * The retained list supplies risk only. It never feeds the enemy target list.
 */
private function bool CaptureMarkedFields(int PlayerID, const out array<StateObjectReference> VisibleEnemies)
{
    local array<PendingDetonationField> Previous;
    local PendingDetonationField Field;
    local int Queries;

    if (`TACTICALRULES == none || PlayerID <= 0 || PlayerID != `TACTICALRULES.GetLocalClientPlayerObjectID())
    {
        DecisionFields.Length = 0;
        return false;
    }
    if (DecisionOwner == PlayerID)
        Previous = DecisionFields;
    DecisionOwner = PlayerID;
    CaptureDecisionDetonations(PlayerID, VisibleEnemies);
    Queries = 2 - DecisionFields.Length;
    foreach Previous(Field)
    {
        if (DecisionFields.Find('EffectID', Field.EffectID) != INDEX_NONE)
            continue;
        if (Queries <= 0)
        {
            bDecisionCoverageComplete = false;
            break;
        }
        if (RefreshDelay(Field, Queries))
            DecisionFields.AddItem(Field);
    }
    return DecisionFields.Length > 0;
}

/** Capture both supported delayed fields once for this controller decision.
 * Pinions retains committed public witnesses across decisions and independently
 * of the recorder. No native preview is recalculated by the candidate loop.
 */
function bool CaptureDelayedThreats(int PlayerID,
    const out array<StateObjectReference> VisibleEnemies)
{
    local bool bPsiBomb;

    bPsiBomb = CaptureMarkedFields(PlayerID, VisibleEnemies);
    if (PinionsWitness == none)
        PinionsWitness = new(self) class'APX_PinionsKnowledge';
    bDecisionPinions = PinionsWitness.PreparePlanningEstimate(PlayerID, VisibleEnemies);
    return bPsiBomb || bDecisionPinions;
}

/** Report comparable risk in nominal-HP units, with a small ranking premium
 * for overlapping Pinions outlines. Damage excludes that premium. Incomplete
 * Pinions evidence can show reduced observed risk without certifying clearance.
 * An unresolved Psi Bomb component still vetoes a proposed endpoint.
 */
function float ReadDelayedRisk(TTile Tile, out float Damage, out int PinionsCenters, out int Coverage, optional out float PsiDamage)
{
    local float PinionsDamage, OverlapRisk;
    local int PinionsCasts, PsiCoverage, PinionsCoverage;

    Damage = -1.0;
    PsiDamage = 0.0;
    PinionsCenters = 0;
    Coverage = 0;
    if (`XWORLD == none || `XWORLD.IsTileOutOfRange(Tile))
        return -1.0;
    PsiCoverage = 1;
    if (DecisionFields.Length > 0)
        PsiDamage = EstimateDetonationExposure(Tile, PsiCoverage);
    PinionsCoverage = 1;
    if (bDecisionPinions)
        PinionsWitness.ReadPlanningExposure(Tile, PinionsDamage, PinionsCenters, PinionsCasts, PinionsCoverage);
    if (PsiDamage < 0.0 && PinionsCenters == 0)
        return -1.0;
    Damage = FMax(0.0, PsiDamage) + PinionsDamage;
    Coverage = Min(PsiCoverage, PinionsCoverage);
    // One point of risk also keeps a witnessed center actionable when the
    // nominal weapon damage is unavailable. It never becomes an HP estimate.
    OverlapRisk = 0.75 * float(Max(0, PinionsCenters - PinionsCasts));
    if (PinionsCenters > 0 && PinionsDamage <= 0.0)
        OverlapRisk += 1.0;
    return Damage + OverlapRisk;
}

/** Is this endpoint a strict reduction in the current measured risk?
 * Preserve the original Psi Bomb-only exit rule. A known positive Pinions
 * contribution may justify a reduction even with some exposure remaining.
 */
function bool CanReduceDelayedRisk(TTile Tile, float Before, out float Relief)
{
    local float After, Damage, PsiDamage;
    local int Centers, Coverage;

    Relief = 0.0;
    After = ReadDelayedRisk(Tile, Damage, Centers, Coverage, PsiDamage);
    if (After < 0.0 || After >= Before || (!bDecisionPinions && After > 0.0))
        return false;
    if (bDecisionPinions && PsiDamage != 0.0)
        return false;
    Relief = Before - After;
    if (Coverage == 0)
        Relief *= 0.75;
    return true;
}

/** Certify the geometric part of one retained Psi Bomb exit using only this
 * decision's existing public outlines. Complete coverage of both ends is
 * required; a zero ranking estimate alone is not clearance. An overlapping
 * Psi or Pinions field (or unresolved coverage) vetoes this retained fallback.
 * Relief is nominal-HP risk units, not an actual damage or movement guarantee.
 * The caller must independently verify the current native path and AP.
 * Ordinary Pinions partial-relief policy in CanReduceDelayedRisk is unchanged.
 */
function bool CheckRetainedPsiExit(TTile Start, TTile End, out float Relief, out string Reason)
{
    local float Before, After, Damage, PsiDamage;
    local int Centers, Coverage;

    Relief = 0.0;
    Reason = "retained_exit_origin_unknown";
    Before = ReadDelayedRisk(Start, Damage, Centers, Coverage, PsiDamage);
    if (Before < 0.0 || Coverage <= 0)
        return false;
    Reason = "retained_exit_no_psi_exposure";
    if (PsiDamage <= 0.0 || Before <= 0.0)
        return false;
    Reason = "retained_exit_endpoint_unknown";
    After = ReadDelayedRisk(End, Damage, Centers, Coverage, PsiDamage);
    if (After < 0.0 || Coverage <= 0)
        return false;
    Reason = "retained_exit_endpoint_exposed";
    if (After != 0.0 || PsiDamage != 0.0 || Centers > 0)
        return false;
    Relief = Before;
    Reason = "retained_exit_outline_clear";
    return true;
}

/** Return nominal template damage summed over current outlines touching Tile.
 * Zero means no measured exposure in this view. A negative result means the
 * absence of exposure could not be estimated. Positive evidence survives a
 * partial view. This is a geometric forecast before target-specific modifiers.
 */
function float EstimateDetonationExposure(TTile Tile, optional out int Coverage)
{
    local XComGameState_Ability Stage2;
    local X2Effect_ApplyWeaponDamage Damage;
    local TTile PreviewTile;
    local float Estimate;
    local int Index;
    local bool bComplete;

    Coverage = 0;
    if (`XWORLD == none || `XWORLD.IsTileOutOfRange(Tile) || DecisionFields.Length == 0)
        return -1.0;
    bComplete = bDecisionCoverageComplete;
    for (Index = 0; Index < DecisionFields.Length; ++Index)
    {
        if (!IsDetonationPreviewCurrent(DecisionFields[Index].PreviewHistory,
            DecisionFields[Index].PreviewWorld, DecisionFields[Index].PreviewFrame,
            DecisionFields[Index].PreviewHistoryIndex, DecisionFields[Index].PreviewTiles.Length))
        {
            bComplete = false;
            continue;
        }
        foreach DecisionFields[Index].PreviewTiles(PreviewTile)
        {
            if (PreviewTile != Tile)
                continue;
            // Stage2's single exact damage effect was validated at this frame.
            Stage2 = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(
                DecisionFields[Index].Stage2ID));
            Damage = X2Effect_ApplyWeaponDamage(Stage2.GetMyTemplate().AbilityMultiTargetEffects[0]);
            if (Damage.EffectDamageValue.Damage <= 0)
                bComplete = false;
            else
                Estimate += float(Damage.EffectDamageValue.Damage)
                    + float(Clamp(Damage.EffectDamageValue.PlusOne, 0, 100)) * 0.01;
            break;
        }
    }
    if (bComplete)
        Coverage = 1;
    if (Estimate > 0.0 || bComplete)
        return Estimate;
    return -1.0;
}

/** Read at most 64 current self-affecting references; require a unique live
 * delayed effect and the matching source-side link. No history scan.
 * Other supported fields or duplicate delayed effects are outside this reader.
 */
private static function XComGameState_Effect ReadActiveDelay(XComGameStateHistory History,
    XComGameState_Unit Source)
{
    local StateObjectReference Ref;
    local XComGameState_Effect EffectState, Selected;
    local X2Effect_Persistent Effect;
    local int AppliedCount;

    if (Source.AffectedByEffects.Length > 64 || Source.AppliedEffects.Length > 64)
        return none;
    foreach Source.AffectedByEffects(Ref)
    {
        if (Ref.ObjectID <= 0)
            return none;
        EffectState = XComGameState_Effect(History.GetGameStateForObjectID(Ref.ObjectID));
        if (EffectState == none || EffectState.ObjectID != Ref.ObjectID || EffectState.bRemoved)
            return none;
        Effect = EffectState.GetX2Effect();
        if (Effect == none)
            return none;
        if (!Effect.IsA('X2Effect_DelayedAbilityActivation'))
            continue;
        if (Selected != none || Effect.Class != class'X2Effect_DelayedAbilityActivation'
            || EffectState.iTurnsRemaining != 1
            || EffectState.ApplyEffectParameters.SourceStateObjectRef.ObjectID != Source.ObjectID
            || EffectState.ApplyEffectParameters.TargetStateObjectRef.ObjectID != Source.ObjectID)
            return none;
        Selected = EffectState;
    }
    if (Selected == none)
        return none;
    AppliedCount = 0;
    foreach Source.AppliedEffects(Ref)
    {
        if (Ref.ObjectID == Selected.ObjectID)
            ++AppliedCount;
    }
    if (AppliedCount != 1)
        return none;
    return Selected;
}

/** Identify the actually applied first stage by its exact mark, delay and
 * disarm mechanisms, not by character or ability names. The names below
 * are dynamic links from the installed template and the recorded application.
 */
private static function X2Effect_MarkValidActivationTiles ReadDelayMark(
    X2AbilityTemplate Template, X2Effect_DelayedAbilityActivation Delay, int EffectIndex)
{
    local X2Effect Effect;
    local X2Effect_MarkValidActivationTiles Mark;
    local int DelayCount, DisableCount;

    if (Template == none || Delay == none || Delay.TriggerEventName == ''
        || Delay.EffectRemovedFn == none
        || Delay.bInfiniteDuration || Delay.iNumTurns != 1
        || Delay.bRemoveWhenSourceDies || Delay.bRemoveWhenTargetDies
        || Delay.bIgnorePlayerCheckOnTick
        || Delay.WatchRule != eGameRule_PlayerTurnBegin
        || Template.AbilityTargetStyle == none
        || Template.AbilityTargetStyle.Class != class'X2AbilityTarget_Cursor'
        || Template.AbilityMultiTargetStyle == none
        || Template.AbilityMultiTargetStyle.Class != class'X2AbilityMultiTarget_Radius'
        || Template.AbilityShooterEffects.Length != 2
        || Template.AbilityMultiTargetEffects.Length > 32
        || Template.AdditionalAbilities.Length > 32
        || EffectIndex < 0 || EffectIndex >= Template.AbilityShooterEffects.Length
        || Template.AbilityShooterEffects[EffectIndex] != Delay)
        return none;
    DelayCount = 0;
    DisableCount = 0;
    foreach Template.AbilityShooterEffects(Effect)
    {
        if (Effect == none)
            return none;
        if (Effect.IsA('X2Effect_DelayedAbilityActivation'))
        {
            if (Effect != Delay)
                return none;
            ++DelayCount;
        }
        if (!Effect.IsA('X2Effect_MarkValidActivationTiles'))
            continue;
        if (Mark != none || Effect.Class != class'X2Effect_MarkValidActivationTiles')
            return none;
        Mark = X2Effect_MarkValidActivationTiles(Effect);
    }
    if (DelayCount != 1 || Mark == none || !Mark.OnlyUseTargetLocation
        || Mark.AbilityToMark == '' || Template.TwoTurnAttackAbility != Mark.AbilityToMark
        || Template.AdditionalAbilities.Find(Mark.AbilityToMark) == INDEX_NONE)
        return none;
    foreach Template.AbilityMultiTargetEffects(Effect)
    {
        if (Effect == none || Effect.Class != class'X2Effect_DisableWeapon')
            return none;
        ++DisableCount;
    }
    if (DisableCount != 1)
        return none;
    return Mark;
}

/** Verify the current second-stage listener and actual fixed native radius
 * declaration. This is a configuration read, not CanActivateAbility or a
 * forecast of a future target list. Reject unsupported targeting modifiers.
 */
private static function X2AbilityMultiTarget_Radius ReadDetonationRadius(
    X2AbilityTemplate Template, name TriggerEvent)
{
    local X2AbilityTrigger_EventListener Listener;
    local X2AbilityMultiTarget_Radius Radius;
    local X2Effect_ApplyWeaponDamage Damage;
    local X2Condition_UnitProperty Living;

    if (Template == none || TriggerEvent == ''
        || Template.AbilityTargetStyle == none
        || Template.AbilityTargetStyle.Class != class'X2AbilityTarget_Self'
        || Template.AbilityToHitCalc == none
        || Template.AbilityToHitCalc.Class != class'X2AbilityToHitCalc_DeadEye'
        || Template.AbilityMultiTargetStyle == none
        || Template.AbilityMultiTargetStyle.Class != class'X2AbilityMultiTarget_Radius'
        || Template.AbilityTriggers.Length != 1
        || Template.AbilityTriggers[0] == none
        || Template.AbilityTriggers[0].Class != class'X2AbilityTrigger_EventListener'
        || Template.AbilityMultiTargetEffects.Length != 1
        || Template.AbilityMultiTargetEffects[0] == none
        || Template.AbilityMultiTargetEffects[0].Class != class'X2Effect_ApplyWeaponDamage'
        || Template.AbilityMultiTargetConditions.Length != 1
        || Template.AbilityMultiTargetConditions[0] == none
        || Template.AbilityMultiTargetConditions[0].Class != class'X2Condition_UnitProperty'
        || Template.bUseThrownGrenadeEffects || Template.bUseLaunchedGrenadeEffects)
        return none;

    Listener = X2AbilityTrigger_EventListener(Template.AbilityTriggers[0]);
    if (Listener.ListenerData.EventID != TriggerEvent
        || Listener.ListenerData.Deferral != ELD_OnStateSubmitted
        || Listener.ListenerData.Filter != eFilter_Unit
        || Listener.ListenerData.OverrideListenerSource != none
        || Listener.ListenerData.EventFn == none)
        return none;
    Radius = X2AbilityMultiTarget_Radius(Template.AbilityMultiTargetStyle);
    if (!(Radius.fTargetRadius > 0.0 && Radius.fTargetRadius <= 1000.0)
        || !(Radius.fTargetCoveragePercentage >= 0.0 && Radius.fTargetCoveragePercentage <= 100.0)
        || Radius.bUseWeaponRadius || Radius.bUseWeaponBlockingCoverFlag
        || !Radius.bIgnoreBlockingCover || Radius.bUseSourceWeaponLocation
        || Radius.AbilityBonusRadii.Length != 0
        || Radius.bAddPrimaryTargetAsMultiTarget || Radius.bExcludeSelfAsTargetIfWithinRadius
        || Radius.bAllowDeadMultiTargetUnits)
        return none;
    Damage = X2Effect_ApplyWeaponDamage(Template.AbilityMultiTargetEffects[0]);
    Living = X2Condition_UnitProperty(Template.AbilityMultiTargetConditions[0]);
    if (!Damage.bAppliesDamage || !Damage.bApplyOnHit || !Damage.bIgnoreArmor
        || Living.ExcludeFriendlyToSource || Living.ExcludeHostileToSource
        || Living.ExcludeAlive || !Living.ExcludeDead || !Living.FailOnNonUnits)
        return none;
    return Radius;
}

/** Verify the actual installed event binding without invoking the listener.
 * Stock FixupRegisterListener uses this same native registration check.
 * Comparing a delegate against a class default could instead depend on its
 * bound object; the private stage-one callback is not invoked or inferred.
 */
private static function bool HasNativeDetonationListener(XComGameState_Ability Stage2,
    name TriggerEvent)
{
    if (Stage2 == none || TriggerEvent == '' || `XEVENTMGR == none)
        return false;
    return `XEVENTMGR.IsRegistered(Stage2, TriggerEvent, ELD_OnStateSubmitted,
        class'XComGameState_Ability'.static.AbilityTriggerEventListener_ValidAbilityLocation);
}

/** Match the exact applied context center to the current single marked tile
 * including Z, then require current public visibility of that field center.
 * The mark is not an outline. No tile-radius or LOS approximation is made.
 */
private static function bool ReadObservedDetonationCenter(XComWorldData World,
    int PlayerID, XComGameState_Effect EffectState, XComGameState_Ability Stage2,
    out TTile Center)
{
    local TTile SavedCenter;
    local vector SavedPosition;

    if (World == none || Stage2.ValidActivationTiles.Length != 1
        || EffectState.ApplyEffectParameters.AbilityInputContext.TargetLocations.Length != 1)
        return false;
    // The WOTC compiler requires an addressable local for native const out Vector.
    SavedPosition = EffectState.ApplyEffectParameters.AbilityInputContext.TargetLocations[0];
    SavedCenter = World.GetTileCoordinatesFromPosition(SavedPosition);
    if (SavedCenter != Stage2.ValidActivationTiles[0] || World.IsTileOutOfRange(SavedCenter)
        || !class'X2TacticalVisibilityHelpers'.static.CanSquadSeeLocation(PlayerID, SavedCenter))
        return false;
    Center = SavedCenter;
    return true;
}

/** Validate the native outline without projecting a unit onto a candidate.
 * An empty or truncated outline cannot supply a negative membership result.
 * Return the Z range of the actual list, including any floors it contains.
 * Use a distinct center parameter for component access in the WOTC compiler.
 */
private static function bool ValidateDetonationPreview(XComWorldData World,
    TTile PreviewCenter, const out array<TTile> Tiles, out int MinZ, out int MaxZ)
{
    local TTile Tile;
    local bool bHasCenter;

    MinZ = PreviewCenter.Z;
    MaxZ = PreviewCenter.Z;
    if (World == none || Tiles.Length == 0 || Tiles.Length > 2048)
        return false;
    foreach Tiles(Tile)
    {
        if (World.IsTileOutOfRange(Tile))
            return false;
        if (Tile == PreviewCenter)
            bHasCenter = true;
        MinZ = Min(MinZ, Tile.Z);
        MaxZ = Max(MaxZ, Tile.Z);
    }
    return bHasCenter;
}

/** Request one stock outline for the committed stage-two center. Bounds
 * limit input radius and retained/inspected tiles. The native implementation
 * controls its own work. The budget counts calls, including rejected output.
 * False means the observation frame changed. True can leave the outline unknown.
 */
private static function bool ReadDetonationPreview(XComGameStateHistory History, XComWorldData World,
    XComGameState_Ability Stage2, X2AbilityMultiTarget_Radius Radius, int HistoryIndex,
    out PendingDetonationField Field, out int RemainingPreviewQueries)
{
    local TTile QueryCenter;
    local vector Location;
    local XComGameState Frame;
    local array<TTile> Tiles;
    local int MinZ, MaxZ;

    if (RemainingPreviewQueries <= 0 || Field.NominalRadiusMeters > 12.0)
        return true;
    Frame = History.GetGameStateFromHistory(HistoryIndex);
    if (Frame == none)
        return true;
    QueryCenter = Field.Center;
    Location = World.GetPositionFromTileCoordinates(QueryCenter);
    --RemainingPreviewQueries;
    Radius.GetValidTilesForLocation(Stage2, Location, Tiles);
    if (History != `XCOMHISTORY || World != `XWORLD
        || History.GetCurrentHistoryIndex() != HistoryIndex
        || History.GetGameStateFromHistory(HistoryIndex) != Frame)
        return false;
    if (!ValidateDetonationPreview(World, QueryCenter, Tiles, MinZ, MaxZ))
        return true;

    Field.PreviewTiles = Tiles;
    Field.PreviewHistory = History;
    Field.PreviewWorld = World;
    Field.PreviewFrame = Frame;
    Field.PreviewHistoryIndex = HistoryIndex;
    Field.PreviewMinZ = MinZ;
    Field.PreviewMaxZ = MaxZ;
    return true;
}

/** Require the exact committed frame as well as its index. Reload and world
 * changes can reuse an index and must discard previous tile membership.
 */
private static function bool IsDetonationPreviewCurrent(XComGameStateHistory History, XComWorldData World,
    XComGameState Frame, int HistoryIndex, int TileCount)
{
    return TileCount > 0 && TileCount <= 2048
        && History != none && History == `XCOMHISTORY
        && World != none && World == `XWORLD && Frame != none
        && HistoryIndex == History.GetCurrentHistoryIndex()
        && Frame == History.GetGameStateFromHistory(HistoryIndex);
}

/** Classify a full 3D tile against up to four current native outlines.
 * Return 1 inside any preview, 0 outside all previews when the caller
 * supplies every relevant active field, or -1 on unknown coverage.
 * These results describe the preview only. Zero cannot certify a safe exit.
 */
static function int ClassifyDetonationPreviewTile(TTile Tile,
    const out array<PendingDetonationField> Fields, bool bComplete)
{
    local int Index;
    local TTile PreviewTile;

    if (`XWORLD == none || `XWORLD.IsTileOutOfRange(Tile) || Fields.Length == 0)
        return -1;
    bComplete = bComplete && Fields.Length <= 4;
    for (Index = 0; Index < Min(4, Fields.Length); ++Index)
    {
        if (!IsDetonationPreviewCurrent(Fields[Index].PreviewHistory, Fields[Index].PreviewWorld,
            Fields[Index].PreviewFrame, Fields[Index].PreviewHistoryIndex, Fields[Index].PreviewTiles.Length))
        {
            bComplete = false;
            continue;
        }
        foreach Fields[Index].PreviewTiles(PreviewTile)
        {
            if (PreviewTile == Tile)
                return 1;
        }
    }
    if (bComplete)
        return 0;
    return -1;
}

/** Read one observed, currently active delayed detonation center.
 * Source must be current and visible to the native local XCOM player.
 * Bound: 64 affected + 64 applied refs, 128 ability refs (two lookups
 * and native FindAbility), 32 entries per inspected stage-one list,
 * fixed-size stage-two declarations, one source/one center visibility test
 * and one read-only native event registration check.
 * True establishes the active center. An optional caller budget enables the
 * current stage-two outline; mechanics of hitting a unit remain unverified.
 * False clears all output on unsupported, stale or conflicting center evidence.
 */
static function bool ReadPendingDetonation(int PlayerID, XComGameState_Unit Source,
    out PendingDetonationField Field, optional out int RemainingPreviewQueries)
{
    local PendingDetonationField Empty;
    local XComGameStateHistory History;
    local XComWorldData World;
    local XComGameState_Effect EffectState;
    local X2Effect_DelayedAbilityActivation Delay;
    local X2Effect_MarkValidActivationTiles Mark;
    local XComGameState_Ability Stage1, Stage2;
    local X2AbilityTemplate FirstTemplate, SecondTemplate;
    local X2AbilityMultiTarget_Radius Radius;
    local int HistoryIndex, FirstID;
    local StateObjectReference SecondRef;
    local TTile Center;

    Field = Empty;
    Field.GeometryStatus = -1;
    History = `XCOMHISTORY;
    World = `XWORLD;
    if (History == none || World == none || `TACTICALRULES == none || Source == none
        || PlayerID <= 0 || PlayerID != `TACTICALRULES.GetLocalClientPlayerObjectID()
        || Source.ObjectID <= 0
        || !class'X2TacticalVisibilityHelpers'.static.CanSquadSeeTarget(PlayerID, Source.ObjectID))
        return false;
    HistoryIndex = History.GetCurrentHistoryIndex();
    if (History.GetGameStateForObjectID(Source.ObjectID) != Source
        || Source.GetAssociatedPlayerID() == PlayerID || Source.GetTeam() == eTeam_XCom
        || Source.bRemoved
        || Source.bRemovedFromPlay || !Source.IsAlive() || Source.IsCivilian()
        || Source.GetMyTemplate() == none || Source.GetMyTemplate().bIsCosmetic
        || Source.Abilities.Length > 128)
        return false;
    EffectState = ReadActiveDelay(History, Source);
    if (EffectState == none)
        return false;
    Delay = X2Effect_DelayedAbilityActivation(EffectState.GetX2Effect());
    FirstID = EffectState.ApplyEffectParameters.AbilityStateObjectRef.ObjectID;
    if (FirstID <= 0 || Source.Abilities.Find('ObjectID', FirstID) == INDEX_NONE
        || EffectState.ApplyEffectParameters.AbilityInputContext.AbilityRef.ObjectID != FirstID
        || EffectState.ApplyEffectParameters.AbilityInputContext.SourceObject.ObjectID != Source.ObjectID
        || EffectState.ApplyEffectParameters.EffectRef.LookupType != TELT_AbilityShooterEffects)
        return false;
    Stage1 = XComGameState_Ability(History.GetGameStateForObjectID(FirstID));
    if (Stage1 == none || Stage1.ObjectID != FirstID || Stage1.bRemoved
        || Stage1.OwnerStateObject.ObjectID != Source.ObjectID)
        return false;
    FirstTemplate = Stage1.GetMyTemplate();
    if (FirstTemplate == none || FirstTemplate.DataName == ''
        || EffectState.ApplyEffectParameters.AbilityInputContext.AbilityTemplateName != FirstTemplate.DataName
        || EffectState.ApplyEffectParameters.EffectRef.SourceTemplateName != FirstTemplate.DataName)
        return false;
    Mark = ReadDelayMark(FirstTemplate, Delay,
        EffectState.ApplyEffectParameters.EffectRef.TemplateEffectLookupArrayIndex);
    if (Mark == none)
        return false;
    SecondRef = Source.FindAbility(Mark.AbilityToMark);
    if (SecondRef.ObjectID <= 0 || SecondRef.ObjectID == FirstID
        || Source.Abilities.Find('ObjectID', SecondRef.ObjectID) == INDEX_NONE)
        return false;
    Stage2 = XComGameState_Ability(History.GetGameStateForObjectID(SecondRef.ObjectID));
    if (Stage2 == none || Stage2.ObjectID != SecondRef.ObjectID || Stage2.bRemoved
        || Stage2.OwnerStateObject.ObjectID != Source.ObjectID)
        return false;
    SecondTemplate = Stage2.GetMyTemplate();
    if (SecondTemplate == none || SecondTemplate.DataName != Mark.AbilityToMark)
        return false;
    Radius = ReadDetonationRadius(SecondTemplate, Delay.TriggerEventName);
    if (Radius == none || !ReadObservedDetonationCenter(World, PlayerID, EffectState, Stage2, Center)
        || !HasNativeDetonationListener(Stage2, Delay.TriggerEventName)
        || History != `XCOMHISTORY || World != `XWORLD
        || History.GetCurrentHistoryIndex() != HistoryIndex)
        return false;

    Field.SourceID = Source.ObjectID;
    Field.EffectID = EffectState.ObjectID;
    Field.Stage2ID = Stage2.ObjectID;
    Field.Center = Center;
    Field.NominalRadiusMeters = Radius.fTargetRadius;
    Field.CoveragePercentage = Radius.fTargetCoveragePercentage;
    if (RemainingPreviewQueries > 0
        && !ReadDetonationPreview(History, World, Stage2, Radius, HistoryIndex, Field, RemainingPreviewQueries))
    {
        Field = Empty;
        Field.GeometryStatus = -1;
        return false;
    }
    return true;
}

/** Existing visible unit snapshot detail. The optional native outline and
 * actual damage-geometry confidence are reported in separate fields.
 */
static function string DescribePendingDetonation(int PlayerID, XComGameState_Unit Source,
    optional out int RemainingPreviewQueries, optional const out array<StateObjectReference> OwnProbes,
    optional APX_HazardKnowledge RecorderWitness, optional out string WitnessReport)
{
    local PendingDetonationField Field;
    local string Preview;

    if (!ReadPendingDetonation(PlayerID, Source, Field, RemainingPreviewQueries))
        return "|pending_detonation=unknown";
    if (RecorderWitness != none)
        WitnessReport = RecorderWitness.AddRecordedDetonation(PlayerID, Field, OwnProbes);
    Preview = "|detonation_preview=unknown";
    if (Field.PreviewTiles.Length > 0)
        Preview = "|detonation_preview=native_tiles_estimate|detonation_preview_tiles=" $ Field.PreviewTiles.Length
            $ "|detonation_preview_min_z=" $ Field.PreviewMinZ $ "|detonation_preview_max_z=" $ Field.PreviewMaxZ
            $ DescribeDetonationPreviewProbes(PlayerID, Field, OwnProbes);
    return "|pending_detonation=active_center|detonation_geometry=unknown"
        $ "|detonation_effect=" $ Field.EffectID
        $ "|detonation_stage2=" $ Field.Stage2ID
        $ "|detonation_x=" $ Field.Center.X $ "|detonation_y=" $ Field.Center.Y
        $ "|detonation_z=" $ Field.Center.Z $ "|detonation_nominal_radius_m=" $ Field.NominalRadiusMeters
        $ "|detonation_coverage=" $ Field.CoveragePercentage $ Preview;
}

/** Save a unique public mark and up to eight own soldiers for history comparison.
 * Ignore currently unseen fields and never consume a second preview query. */
private function string AddRecordedDetonation(int PlayerID, const out PendingDetonationField Field,
    const out array<StateObjectReference> OwnProbes)
{
    local RecordedDetonation Witness, Existing;
    local XComGameState_Unit UnitState;
    local int Index;
    local string Details;

    foreach RecordedDetonations(Existing)
    {
        if (Existing.Field.EffectID == Field.EffectID)
            return "";
    }
    if (RecordedDetonations.Length >= 32)
    {
        if (bRecordedWitnessBudget)
            return "";
        bRecordedWitnessBudget = true;
        return "|detonation_effect=" $ Field.EffectID $ "|psi_observation=witness_budget";
    }
    Witness.Field = Field;
    Witness.ObservedAt = `XCOMHISTORY.GetCurrentHistoryIndex();
    for (Index = 0; Index < Min(8, OwnProbes.Length); ++Index)
    {
        UnitState = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(OwnProbes[Index].ObjectID));
        if (!IsRecordedPsiProbe(UnitState, PlayerID) || Witness.Probes.Find('ObjectID', UnitState.ObjectID) != INDEX_NONE)
            continue;
        Witness.Probes.AddItem(OwnProbes[Index]);
        if (Details != "")
            Details $= ",";
        Details $= UnitState.ObjectID $ ":" $ RecordedPsiTile(UnitState.TileLocation)
            $ ":" $ RecordedPsiOutline(Field, UnitState.TileLocation);
    }
    RecordedDetonations.AddItem(Witness);
    return "|detonation_effect=" $ Field.EffectID $ "|detonation_stage2=" $ Field.Stage2ID
        $ "|psi_observation=witnessed|detonation_preview_own=" $ Details
        $ "|detonation_x=" $ Field.Center.X $ "|detonation_y=" $ Field.Center.Y $ "|detonation_z=" $ Field.Center.Z;
}

/** Restrict positions and outcomes to living, present units owned by the local player. */
private static function bool IsRecordedPsiProbe(XComGameState_Unit UnitState, int PlayerID)
{
    return UnitState != none && UnitState.GetAssociatedPlayerID() == PlayerID && UnitState.GetTeam() == eTeam_XCom
        && UnitState.IsAlive() && !UnitState.bRemoved && !UnitState.bRemovedFromPlay
        && UnitState.GetMyTemplate() != none && !UnitState.GetMyTemplate().bIsCosmetic;
}

/** Serialize a full 3D tile in one field, preserving native coordinates. */
private static function string RecordedPsiTile(TTile Tile)
{
    return string(Tile.X) $ ":" $ Tile.Y $ ":" $ Tile.Z;
}

/** Test against the stored outline estimate from the observed mark, not a hit mask. */
private static function int RecordedPsiOutline(const out PendingDetonationField Field, TTile Tile)
{
    local TTile OutlineTile;

    if (Field.PreviewTiles.Length == 0)
        return -1;
    foreach Field.PreviewTiles(OutlineTile)
    {
        if (OutlineTile == Tile)
            return 1;
    }
    return 0;
}

/** A completed stage must reuse the witnessed ability, source and exact 3D center. */
private static function bool MatchesRecordedPsiStage(const out PendingDetonationField Field,
    XComGameStateContext_Ability Context)
{
    local vector Location;

    if (Context == none || `XWORLD == none || Context.InterruptionStatus == eInterruptionStatus_Interrupt
        || Context.InputContext.SourceObject.ObjectID != Field.SourceID
        || Context.InputContext.AbilityRef.ObjectID != Field.Stage2ID
        || Context.InputContext.TargetLocations.Length != 1)
        return false;
    Location = Context.InputContext.TargetLocations[0];
    return `XWORLD.GetTileCoordinatesFromPosition(Location) == Field.Center;
}

/** Prove the exact still-active witnessed effect, or its committed removal in
 * the same native event chain. A prior gap invalidates the association. */
private static function bool HasRecordedPsiLink(const out RecordedDetonation Witness, XComGameStateHistory History,
    XComGameState Frame, int BeforeIndex, int LastGap)
{
    local XComGameState_Effect EffectState;
    local XComGameStateContext Context, RemovalContext;
    local vector Location;

    if (LastGap > Witness.ObservedAt || BeforeIndex < Witness.ObservedAt
        || History.GetGameStateFromHistory(BeforeIndex) == none)
        return false;
    EffectState = XComGameState_Effect(History.GetGameStateForObjectID(
        Witness.Field.EffectID, eReturnType_Reference, BeforeIndex));
    if (EffectState != none && !EffectState.bRemoved && EffectState.iTurnsRemaining == 1
        && EffectState.ApplyEffectParameters.SourceStateObjectRef.ObjectID == Witness.Field.SourceID
        && EffectState.ApplyEffectParameters.TargetStateObjectRef.ObjectID == Witness.Field.SourceID
        && EffectState.ApplyEffectParameters.AbilityInputContext.TargetLocations.Length == 1)
    {
        Location = EffectState.ApplyEffectParameters.AbilityInputContext.TargetLocations[0];
        return `XWORLD.GetTileCoordinatesFromPosition(Location) == Witness.Field.Center;
    }
    if (Witness.RemovalFrame == none || Witness.RemovalFrame.HistoryIndex > BeforeIndex)
        return false;
    if (Frame.ParentGameState == Witness.RemovalFrame)
        return true;
    Context = Frame.GetContext();
    RemovalContext = Witness.RemovalFrame.GetContext();
    return Context != none && RemovalContext != none && Context.EventChainStartIndex >= 0
        && Context.EventChainStartIndex == RemovalContext.EventChainStartIndex;
}

/** Observe removal only for this known effect and this committed delta. */
private static function bool RemovesRecordedPsiEffect(const out RecordedDetonation Witness, XComGameState Frame)
{
    local XComGameState_Effect EffectState;

    EffectState = XComGameState_Effect(Frame.GetGameStateForObjectID(Witness.Field.EffectID));
    return EffectState != none && EffectState.bRemoved
        && EffectState.ApplyEffectParameters.SourceStateObjectRef.ObjectID == Witness.Field.SourceID
        && EffectState.ApplyEffectParameters.TargetStateObjectRef.ObjectID == Witness.Field.SourceID;
}

/** Inspect one committed delta per witnessed mark. Positions are actual own
 * states. Resolve only one unambiguous linked effect for the activation. */
function ObserveRecordedDetonationFrame(int PlayerID, XComGameStateHistory History, XComGameState Frame,
    int BeforeIndex, int LastGap, out array<string> Moves, out array<string> Outcomes)
{
    local XComGameStateContext_Ability Context;
    local array<int> Candidates;
    local RecordedDetonation Witness;
    local int Index, Verified, VerifiedCount;

    Context = XComGameStateContext_Ability(Frame.GetContext());
    Verified = INDEX_NONE;
    for (Index = 0; Index < RecordedDetonations.Length; ++Index)
    {
        if (RecordedDetonations[Index].bResolved || Frame.HistoryIndex <= RecordedDetonations[Index].ObservedAt)
            continue;
        Witness = RecordedDetonations[Index];
        if (Witness.RemovalFrame == none && RemovesRecordedPsiEffect(Witness, Frame))
        {
            Witness.RemovalFrame = Frame;
            RecordedDetonations[Index].RemovalFrame = Frame;
        }
        if (!MatchesRecordedPsiStage(Witness.Field, Context))
            continue;
        Candidates.AddItem(Index);
        if (HasRecordedPsiLink(Witness, History, Frame, BeforeIndex, LastGap))
        {
            Verified = Index;
            ++VerifiedCount;
        }
    }
    if (VerifiedCount == 1)
    {
        RecordedDetonations[Verified].bResolved = true;
        Witness = RecordedDetonations[Verified];
        DescribeRecordedPsiResults(PlayerID, History, Frame, BeforeIndex, Context, Witness, Outcomes);
    }
    foreach Candidates(Index)
    {
        if (VerifiedCount != 1)
            Outcomes.AddItem("|detonation_effect=" $ RecordedDetonations[Index].Field.EffectID
                $ "|psi_resolution=unverified_effect_link");
    }
    if (BeforeIndex < 0 || LastGap >= BeforeIndex || History.GetGameStateFromHistory(BeforeIndex) == none)
        return;
    for (Index = 0; Index < RecordedDetonations.Length; ++Index)
    {
        if (!RecordedDetonations[Index].bResolved && BeforeIndex >= RecordedDetonations[Index].ObservedAt
            && RecordedDetonations[Index].RemovalFrame == none)
        {
            Witness = RecordedDetonations[Index];
            DescribeRecordedPsiMoves(PlayerID, History, Frame, BeforeIndex, Witness, Moves);
        }
    }
}

/** Report changed soldier tiles from adjacent committed states, including re-entry. */
private static function DescribeRecordedPsiMoves(int PlayerID, XComGameStateHistory History, XComGameState Frame,
    int BeforeIndex, const out RecordedDetonation Witness, out array<string> Moves)
{
    local StateObjectReference Probe;
    local XComGameState_Unit BeforeUnit, UnitState;

    foreach Witness.Probes(Probe)
    {
        UnitState = XComGameState_Unit(Frame.GetGameStateForObjectID(Probe.ObjectID));
        if (UnitState == none)
            continue;
        BeforeUnit = XComGameState_Unit(History.GetGameStateForObjectID(Probe.ObjectID, eReturnType_Reference, BeforeIndex));
        if (!IsRecordedPsiProbe(BeforeUnit, PlayerID) || !IsRecordedPsiProbe(UnitState, PlayerID))
        {
            Moves.AddItem("|detonation_effect=" $ Witness.Field.EffectID $ "|target=" $ Probe.ObjectID
                $ "|psi_position=unknown");
            continue;
        }
        if (BeforeUnit.TileLocation == UnitState.TileLocation)
            continue;
        Moves.AddItem("|detonation_effect=" $ Witness.Field.EffectID $ "|target=" $ Probe.ObjectID
            $ "|psi_tile=" $ RecordedPsiTile(UnitState.TileLocation)
            $ "|psi_preview=" $ RecordedPsiOutline(Witness.Field, UnitState.TileLocation));
    }
}

/** Report the native selected target and single effect application when known.
 * Absence of a hit at a location is never derived from the preview. */
private static function string RecordedPsiTargetResult(XComGameStateContext_Ability Context, int UnitID)
{
    local int Index, TargetIndex, TargetCount;
    local string Fields;

    if (Context.InputContext.MultiTargets.Length > 256)
        return "|psi_target_result=unknown";
    for (Index = 0; Index < Context.InputContext.MultiTargets.Length; ++Index)
    {
        if (Context.InputContext.MultiTargets[Index].ObjectID == UnitID)
        {
            TargetIndex = Index;
            ++TargetCount;
        }
    }
    if (TargetCount == 0 && Context.ResultContext.EffectRedirects.Length == 0)
        return "|psi_target_result=not_selected";
    if (TargetCount != 1 || TargetIndex >= Context.ResultContext.MultiTargetHitResults.Length)
        return "|psi_target_result=unknown";
    Fields = "|psi_target_result=selected|psi_hit=" $ string(Context.ResultContext.MultiTargetHitResults[TargetIndex]);
    if (TargetIndex < Context.ResultContext.MultiTargetEffectResults.Length
        && Context.ResultContext.MultiTargetEffectResults[TargetIndex].ApplyResults.Length == 1)
        Fields $= "|psi_apply=" $ string(Context.ResultContext.MultiTargetEffectResults[TargetIndex].ApplyResults[0]);
    return Fields;
}

/** Return indices of native results from the exact multi-target damage effect.
 * This remains usable when the generic damage recorder masks the caster. */
private static function string RecordedPsiDamageIndices(XComGameState_Unit UnitState, XComGameStateContext_Ability Context)
{
    local int Index, First;
    local string Indices;

    if (UnitState == none)
        return "";
    First = Max(0, UnitState.DamageResults.Length - 64);
    for (Index = First; Index < UnitState.DamageResults.Length; ++Index)
    {
        if (UnitState.DamageResults[Index].Context != Context
            || UnitState.DamageResults[Index].SourceEffect.AbilityStateObjectRef.ObjectID != Context.InputContext.AbilityRef.ObjectID
            || UnitState.DamageResults[Index].SourceEffect.SourceStateObjectRef.ObjectID != Context.InputContext.SourceObject.ObjectID
            || UnitState.DamageResults[Index].SourceEffect.TargetStateObjectRef.ObjectID != UnitState.ObjectID
            || UnitState.DamageResults[Index].SourceEffect.EffectRef.SourceTemplateName != Context.InputContext.AbilityTemplateName
            || UnitState.DamageResults[Index].SourceEffect.EffectRef.LookupType != TELT_AbilityMultiTargetEffects
            || UnitState.DamageResults[Index].SourceEffect.EffectRef.TemplateEffectLookupArrayIndex != 0)
            continue;
        if (Indices != "")
            Indices $= ",";
        Indices $= string(Index);
    }
    if (Indices == "")
        return "";
    return "|psi_damage_indices=" $ Indices;
}

/** Emit one verified detonation and each originally observed own soldier's
 * pre-detonation position, native target result, and exact damage references. */
private static function DescribeRecordedPsiResults(int PlayerID, XComGameStateHistory History, XComGameState Frame,
    int BeforeIndex, XComGameStateContext_Ability Context, const out RecordedDetonation Witness, out array<string> Outcomes)
{
    local StateObjectReference Probe;
    local XComGameState_Unit BeforeUnit, AfterUnit;
    local string Shared, Position;

    Shared = "|detonation_effect=" $ Witness.Field.EffectID $ "|psi_resolution=committed";
    Outcomes.AddItem(Shared);
    foreach Witness.Probes(Probe)
    {
        BeforeUnit = XComGameState_Unit(History.GetGameStateForObjectID(Probe.ObjectID, eReturnType_Reference, BeforeIndex));
        if (!IsRecordedPsiProbe(BeforeUnit, PlayerID))
        {
            Outcomes.AddItem(Shared $ "|target=" $ Probe.ObjectID $ "|psi_target_result=unknown");
            continue;
        }
        AfterUnit = XComGameState_Unit(Frame.GetGameStateForObjectID(Probe.ObjectID));
        Position = "|psi_tile=" $ RecordedPsiTile(BeforeUnit.TileLocation)
            $ "|psi_preview=" $ RecordedPsiOutline(Witness.Field, BeforeUnit.TileLocation);
        Outcomes.AddItem(Shared $ "|target=" $ Probe.ObjectID $ Position $ RecordedPsiTargetResult(Context, Probe.ObjectID)
            $ RecordedPsiDamageIndices(AfterUnit, Context));
    }
}

/** Record the preview classification of up to eight current local soldiers.
 * The originating unit snapshot supplies the reference list. Each token
 * gives ID, X, Y, Z and preview status for comparison with the native result.
 */
private static function string DescribeDetonationPreviewProbes(int PlayerID,
    const out PendingDetonationField Field, const out array<StateObjectReference> OwnProbes)
{
    local array<PendingDetonationField> Fields;
    local XComGameState_Unit Soldier;
    local TTile Tile;
    local int Index, Status;
    local string Details;

    if (OwnProbes.Length == 0 || !IsDetonationPreviewCurrent(Field.PreviewHistory, Field.PreviewWorld,
        Field.PreviewFrame, Field.PreviewHistoryIndex, Field.PreviewTiles.Length))
        return "";
    Fields.AddItem(Field);
    for (Index = 0; Index < Min(8, OwnProbes.Length); ++Index)
    {
        Soldier = XComGameState_Unit(Field.PreviewHistory.GetGameStateForObjectID(OwnProbes[Index].ObjectID));
        if (Soldier == none || Soldier.GetAssociatedPlayerID() != PlayerID
            || Soldier.GetTeam() != eTeam_XCom || !Soldier.IsAlive() || Soldier.bRemoved || Soldier.bRemovedFromPlay)
            continue;
        Tile = Soldier.TileLocation;
        Status = ClassifyDetonationPreviewTile(Tile, Fields, true);
        if (Details != "")
            Details $= ",";
        Details $= Soldier.ObjectID $ ":" $ Tile.X $ ":" $ Tile.Y $ ":" $ Tile.Z $ ":" $ Status;
    }
    if (Details == "")
        return "";
    return "|detonation_preview_own=" $ Details;
}

static function bool PoisonCloudIsHarmful(bool bContainsPoison, bool bRobotic,
    bool bImmuneToPoison)
{
    return bContainsPoison && !bRobotic && !bImmuneToPoison;
}

static function bool MayCrossStartingPoison(bool bStartedInPoison,
    bool bAlreadyReachedCleanTile, bool bStepInPoison, bool bOtherHazard)
{
    // Only a continuous prefix of the starting cloud may be crossed to leave
    // it. The caller must separately require a clean final destination.
    return bStartedInPoison && !bAlreadyReachedCleanTile
        && bStepInPoison && !bOtherHazard;
}

static function bool IsKnownPoisonCloudAtTile(XComGameState_Unit UnitState, TTile Tile)
{
    local XComWorldData WorldData;

    if (UnitState == none)
        return false;
    // Our current tile is public even during temporary visibility changes.
    // Query other tiles only after confirming current squad visibility.
    if (Tile != UnitState.TileLocation
        && !class'X2TacticalVisibilityHelpers'.static.CanSquadSeeLocation(
            UnitState.GetAssociatedPlayerID(), Tile))
        return false;
    WorldData = `XWORLD;
    if (WorldData == none)
        return false;
    return WorldData.TileContainsPoison(Tile);
}

static function bool IsHarmfulPoisonCloudAtTile(XComGameState_Unit UnitState, TTile Tile)
{
    if (!IsKnownPoisonCloudAtTile(UnitState, Tile))
        return false;
    // CreatePoisonedStatusEffect excludes robots and tags its damage Poison.
    // Existing Poisoned is not immunity: its duplicate response is Refresh.
    return PoisonCloudIsHarmful(true, UnitState.IsRobotic(),
        UnitState.IsImmuneToDamage('Poison'));
}

static function bool NeedsPoisonEscape(XComGameState_Unit UnitState)
{
    if (UnitState == none)
        return false;
    return IsHarmfulPoisonCloudAtTile(UnitState, UnitState.TileLocation);
}

static function bool HasBlockingHazard(XComGameState_Unit UnitState, TTile Tile)
{
    if (UnitState == none)
        return true;
    // Keep the native guard for all other hazard types. The explicit public
    // cloud check also applies when this soldier is already poisoned.
    return class'XComPath'.static.TileContainsHazard(UnitState, Tile)
        || IsHarmfulPoisonCloudAtTile(UnitState, Tile);
}

static function bool CanCrossStartingPoisonTile(XComGameState_Unit UnitState,
    TTile Tile, bool bAlreadyReachedCleanTile)
{
    local XComWorldData WorldData;

    if (bAlreadyReachedCleanTile || !NeedsPoisonEscape(UnitState)
        || !IsHarmfulPoisonCloudAtTile(UnitState, Tile))
        return false;
    // The harmful-poison check has already gated this tile on squad visibility.
    // Never waive a fire/acid check just because poison also covers the tile.
    WorldData = `XWORLD;
    if (WorldData == none)
        return false;
    return MayCrossStartingPoison(true, bAlreadyReachedCleanTile, true,
        WorldData.TileContainsFire(Tile) || WorldData.TileContainsAcid(Tile));
}
