// Read-only witness of stock Blazing Pinions. Coordinates are observed marks,
// not a damage footprint or a forecast of the caster's next action.
class APX_PinionsKnowledge extends Object;

struct PinionsImpact
{
    var int Slot;
    var TTile Tile;
    var vector Position;
};

struct PinionsField
{
    var int SourceID, Stage2ID, CastHistory, ExpectedCount, ResultHistory;
    var int DelayID, MarkerID, WorldFXID;
    var name Stage2Name;
    var bool bDelayRemoved, bMarkerRemoved, bWorldFXRemoved;
    var array<PinionsImpact> Impacts;
    var string LastReport;
};

var private array<PinionsField> Fields;
var private XComGameStateHistory WitnessHistory;
var private XComWorldData WitnessWorld;
var private XComGameState WitnessFrame;

/** A stock phase-two trigger, damage mechanism and cleanup registration.
 * Read installed metadata and registration. Never invoke the callback.
 */
private static function bool HasPinionsListener(XComGameState_Ability Stage2,
    X2Effect_DelayedAbilityActivation Delay, name MarkerName, name WorldFXName)
{
    local X2AbilityTemplate Template;
    local X2AbilityTrigger_EventListener Listener;
    local X2Effect_RemoveEffects Cleanup;
    local X2Effect_ApplyWeaponDamage Damage;

    Template = Stage2.GetMyTemplate();
    if (Template == none || Template.AbilityMultiTargetStyle == none
        || Template.AbilityMultiTargetStyle.Class != class'X2AbilityMultiTarget_Radius'
        || Template.AbilityTriggers.Length != 1 || Template.AbilityShooterEffects.Length != 1
        || Template.AbilityMultiTargetEffects.Length != 1)
        return false;
    Listener = X2AbilityTrigger_EventListener(Template.AbilityTriggers[0]);
    Cleanup = X2Effect_RemoveEffects(Template.AbilityShooterEffects[0]);
    Damage = X2Effect_ApplyWeaponDamage(Template.AbilityMultiTargetEffects[0]);
    if (Listener == none || Listener.Class != class'X2AbilityTrigger_EventListener'
        || Listener.ListenerData.EventID != Delay.TriggerEventName
        || Listener.ListenerData.Deferral != ELD_OnStateSubmitted
        || Listener.ListenerData.Filter != eFilter_Unit
        || Listener.ListenerData.OverrideListenerSource != none
        || Cleanup == none || Cleanup.Class != class'X2Effect_RemoveEffects'
        || Cleanup.EffectNamesToRemove.Length != 2
        || Cleanup.EffectNamesToRemove.Find(MarkerName) == INDEX_NONE
        || Cleanup.EffectNamesToRemove.Find(WorldFXName) == INDEX_NONE
        || Damage == none || Damage.Class != class'X2Effect_ApplyWeaponDamage'
        || !Damage.bApplyWorldEffectsForEachTargetLocation || `XEVENTMGR == none)
        return false;
    return `XEVENTMGR.IsRegistered(Stage2, Delay.TriggerEventName, ELD_OnStateSubmitted,
        class'XComGameState_Ability'.static.AbilityTriggerEventListener_BlazingPinions);
}

/** Match three active self-effects to the installed first-stage shooter slots.
 * Inspect at most 64 affecting references and require the source-side links.
 * The phase-one marker is the same effect read by the native phase-two listener.
 */
private static function bool ReadPinionsEffects(XComGameState_Unit Source,
    XComGameState_Ability Stage1, out array<XComGameState_Effect> CastEffects)
{
    local XComGameState_Effect Instance;
    local StateObjectReference Ref;
    local X2AbilityTemplate Template;
    local int Slot;

    CastEffects.Length = 3;
    Template = Stage1.GetMyTemplate();
    if (Source.AffectedByEffects.Length > 64 || Source.AppliedEffects.Length > 64)
        return false;
    foreach Source.AffectedByEffects(Ref)
    {
        Instance = XComGameState_Effect(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
        if (Instance == none || Instance.ObjectID != Ref.ObjectID || Instance.bRemoved
            || Instance.ApplyEffectParameters.AbilityStateObjectRef.ObjectID != Stage1.ObjectID)
            continue;
        Slot = Instance.ApplyEffectParameters.EffectRef.TemplateEffectLookupArrayIndex;
        if (Slot < 0 || Slot >= CastEffects.Length || CastEffects[Slot] != none
            || Instance.GetX2Effect() != Template.AbilityShooterEffects[Slot]
            || Instance.ApplyEffectParameters.EffectRef.LookupType != TELT_AbilityShooterEffects
            || Instance.ApplyEffectParameters.EffectRef.SourceTemplateName != Template.DataName
            || Instance.ApplyEffectParameters.SourceStateObjectRef.ObjectID != Source.ObjectID
            || Instance.ApplyEffectParameters.TargetStateObjectRef.ObjectID != Source.ObjectID
            || Source.AppliedEffects.Find('ObjectID', Ref.ObjectID) == INDEX_NONE)
            return false;
        CastEffects[Slot] = Instance;
    }
    return CastEffects[0] != none && CastEffects[1] != none && CastEffects[2] != none;
}

/** Read only publicly visible impact centers, retaining both exact XYZ and
 * native tile XYZ. Index zero is the flight/landing position. Up to eight
 * impacts are inspected, and the original index is kept for result matching.
 */
private static function bool ReadPublicImpacts(int PlayerID,
    XComGameState_Effect Marker, XComGameState_Effect WorldFX,
    int MaxImpacts, int HistoryIndex, out PinionsField Field)
{
    local XComGameState CastFrame;
    local XComGameStateContext_Ability CastContext;
    local PinionsImpact Impact;
    local int Slot, Count;

    CastFrame = Marker.GetParentGameState();
    if (CastFrame == none || CastFrame.HistoryIndex < 0 || CastFrame.HistoryIndex > HistoryIndex
        || CastFrame != `XCOMHISTORY.GetGameStateFromHistory(CastFrame.HistoryIndex)
        || WorldFX.GetParentGameState() != CastFrame)
        return false;
    CastContext = XComGameStateContext_Ability(CastFrame.GetContext());
    if (CastContext == none || CastContext.InterruptionStatus == eInterruptionStatus_Interrupt
        || CastContext.InputContext.SourceObject.ObjectID != Field.SourceID
        || CastContext.InputContext.AbilityRef.ObjectID
            != Marker.ApplyEffectParameters.AbilityStateObjectRef.ObjectID)
        return false;
    Count = Marker.ApplyEffectParameters.AbilityInputContext.TargetLocations.Length;
    if (Count < 2 || Count > 1 + Min(8, MaxImpacts)
        || CastContext.InputContext.TargetLocations.Length != Count
        || WorldFX.ApplyEffectParameters.AbilityInputContext.TargetLocations.Length != Count)
        return false;
    Field.CastHistory = CastFrame.HistoryIndex;
    Field.ExpectedCount = Count - 1;
    for (Slot = 1; Slot < Count; ++Slot)
    {
        Impact.Position = Marker.ApplyEffectParameters.AbilityInputContext.TargetLocations[Slot];
        if (Impact.Position != CastContext.InputContext.TargetLocations[Slot]
            || Impact.Position != WorldFX.ApplyEffectParameters.AbilityInputContext.TargetLocations[Slot])
            return false;
        Impact.Slot = Slot;
        Impact.Tile = `XWORLD.GetTileCoordinatesFromPosition(Impact.Position);
        if (`XWORLD.IsTileOutOfRange(Impact.Tile))
            return false;
        if (class'X2TacticalVisibilityHelpers'.static.CanSquadSeeLocation(PlayerID, Impact.Tile))
            Field.Impacts.AddItem(Impact);
    }
    return Field.Impacts.Length > 0;
}

/** Validate the stock first/second stages and their committed marker triplet.
 * The visible roster is supplied by the recorder. Source AP, ammo, cooldown
 * and future targets are outside this read. Output is used only on success.
 */
private static function bool ReadVisibleCast(int PlayerID, XComGameState_Unit Source,
    int HistoryIndex, out PinionsField Field)
{
    local PinionsField Empty;
    local XComGameState_Ability Stage1, Stage2;
    local X2AbilityTemplate First;
    local X2AbilityMultiTarget_BlazingPinions Selection;
    local X2Effect_DelayedAbilityActivation Delay;
    local X2Effect_Persistent Marker;
    local X2Effect_ApplyBlazingPinionsTargetToWorld WorldFX;
    local array<XComGameState_Effect> Instances;

    Field = Empty;
    if (Source == none
        || !class'X2TacticalVisibilityHelpers'.static.CanSquadSeeTarget(PlayerID, Source.ObjectID)
        || !Source.IsAlive() || Source.bRemoved || Source.bRemovedFromPlay
        || Source.GetAssociatedPlayerID() == PlayerID || Source.GetTeam() == eTeam_XCom
        || Source.Abilities.Length > 128)
        return false;
    Stage1 = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(
        Source.FindAbility('BlazingPinionsStage1').ObjectID));
    if (Stage1 == none || Stage1.bRemoved || Stage1.OwnerStateObject.ObjectID != Source.ObjectID)
        return false;
    First = Stage1.GetMyTemplate();
    if (First == none || First.DataName != 'BlazingPinionsStage1'
        || First.TargetingMethod != class'X2TargetingMethod_BlazingPinions'
        || First.AbilityShooterEffects.Length != 3 || First.TwoTurnAttackAbility == '')
        return false;
    Selection = X2AbilityMultiTarget_BlazingPinions(First.AbilityMultiTargetStyle);
    Delay = X2Effect_DelayedAbilityActivation(First.AbilityShooterEffects[0]);
    Marker = X2Effect_Persistent(First.AbilityShooterEffects[1]);
    WorldFX = X2Effect_ApplyBlazingPinionsTargetToWorld(First.AbilityShooterEffects[2]);
    if (Selection == none || Selection.Class != class'X2AbilityMultiTarget_BlazingPinions'
        || Delay == none || Delay.Class != class'X2Effect_DelayedAbilityActivation'
        || Delay.bInfiniteDuration || Delay.iNumTurns != 1 || Delay.bIgnorePlayerCheckOnTick
        || Delay.WatchRule != eGameRule_PlayerTurnBegin || Delay.TriggerEventName == ''
        || Delay.EffectRemovedFn == none || Delay.bRemoveWhenSourceDies || Delay.bRemoveWhenTargetDies
        || Marker == none || Marker.Class != class'X2Effect_Persistent' || !Marker.bInfiniteDuration
        || Marker.EffectName != class'X2Ability_Archon'.default.BlazingPinionsStage1EffectName
        || WorldFX == none || WorldFX.Class != class'X2Effect_ApplyBlazingPinionsTargetToWorld')
        return false;
    Stage2 = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(
        Source.FindAbility(First.TwoTurnAttackAbility).ObjectID));
    if (Stage2 == none || Stage2.bRemoved || Stage2.OwnerStateObject.ObjectID != Source.ObjectID
        || Stage2.GetMyTemplateName() != First.TwoTurnAttackAbility
        || !ReadPinionsEffects(Source, Stage1, Instances) || Instances[0].iTurnsRemaining != 1
        || Instances[0].GetParentGameState() != Instances[1].GetParentGameState()
        || !HasPinionsListener(Stage2, Delay, Marker.EffectName, WorldFX.EffectName))
        return false;
    Field.SourceID = Source.ObjectID;
    Field.Stage2ID = Stage2.ObjectID;
    Field.Stage2Name = First.TwoTurnAttackAbility;
    Field.DelayID = Instances[0].ObjectID;
    Field.MarkerID = Instances[1].ObjectID;
    Field.WorldFXID = Instances[2].ObjectID;
    return ReadPublicImpacts(PlayerID, Instances[1], Instances[2], Selection.NumTargetsRequired,
        HistoryIndex, Field);
}

/** A world/history change or replacement of the last committed frame drops
 * this mission's witnesses, even if a new game reuses the same indices.
 */
private function bool IsWitnessEpochCurrent()
{
    return WitnessHistory != none && WitnessHistory == `XCOMHISTORY
        && WitnessWorld != none && WitnessWorld == `XWORLD && WitnessFrame != none
        && WitnessFrame.HistoryIndex <= WitnessHistory.GetCurrentHistoryIndex()
        && WitnessFrame == WitnessHistory.GetGameStateFromHistory(WitnessFrame.HistoryIndex);
}

/** Check a committed, non-interrupted native result against every retained
 * public center. Unseen centers are matched by cast size, never reported.
 */
private static function bool IsPinionsResult(XComGameStateContext_Ability Context,
    const out PinionsField Field)
{
    local PinionsImpact Impact;

    if (Context == none || Context.InterruptionStatus == eInterruptionStatus_Interrupt
        || Context.InputContext.SourceObject.ObjectID != Field.SourceID
        || Context.InputContext.AbilityRef.ObjectID != Field.Stage2ID
        || Context.InputContext.AbilityTemplateName != Field.Stage2Name
        || Context.InputContext.TargetLocations.Length != Field.ExpectedCount)
        return false;
    foreach Field.Impacts(Impact)
    {
        if (Context.InputContext.TargetLocations[Impact.Slot - 1] != Impact.Position)
            return false;
    }
    return true;
}

/** Tie a result to the original marker still present immediately beforehand.
 * A later use by the same caster at the same XYZ cannot consume an old cast.
 */
private function bool MarkerPrecedesResult(const out PinionsField Field, int ResultIndex)
{
    local XComGameState_Effect Marker;
    local XComGameState CastFrame;
    local int BeforeIndex;

    BeforeIndex = ResultIndex - 1;
    if (BeforeIndex < Field.CastHistory || WitnessHistory.GetGameStateFromHistory(BeforeIndex) == none)
        return false;
    Marker = XComGameState_Effect(WitnessHistory.GetGameStateForObjectID(
        Field.MarkerID, eReturnType_Reference, BeforeIndex));
    if (Marker == none || Marker.ObjectID != Field.MarkerID || Marker.bRemoved)
        return false;
    CastFrame = Marker.GetParentGameState();
    return CastFrame != none && CastFrame.HistoryIndex == Field.CastHistory
        && CastFrame == WitnessHistory.GetGameStateFromHistory(Field.CastHistory);
}

/** Consume already witnessed fields from the recorder's bounded history
 * drain. Explicit effect-removal IDs remain usable if objects were purged.
 * Pending marks are never cleared by a death/visibility notification alone.
 */
function ObserveFrame(XComGameState Frame)
{
    local XComGameStateContext_Ability AbilityContext;
    local XComGameStateContext_EffectRemoved Removal;
    local PinionsField Field;
    local int Index;

    if (Fields.Length == 0 || !IsWitnessEpochCurrent()
        || Frame == none || Frame.HistoryIndex > WitnessHistory.GetCurrentHistoryIndex()
        || Frame != WitnessHistory.GetGameStateFromHistory(Frame.HistoryIndex))
        return;
    AbilityContext = XComGameStateContext_Ability(Frame.GetContext());
    Removal = XComGameStateContext_EffectRemoved(Frame.GetContext());
    for (Index = 0; Index < Fields.Length; ++Index)
    {
        Field = Fields[Index];
        if (Frame.HistoryIndex <= Field.CastHistory)
            continue;
        if (Field.ResultHistory == 0 && IsPinionsResult(AbilityContext, Field)
            && MarkerPrecedesResult(Field, Frame.HistoryIndex))
            Fields[Index].ResultHistory = Frame.HistoryIndex;
        if (Removal != none && Removal.RemovedEffects.Length <= 64)
        {
            Fields[Index].bDelayRemoved = Fields[Index].bDelayRemoved
                || Removal.RemovedEffects.Find('ObjectID', Fields[Index].DelayID) != INDEX_NONE;
            Fields[Index].bMarkerRemoved = Fields[Index].bMarkerRemoved
                || Removal.RemovedEffects.Find('ObjectID', Fields[Index].MarkerID) != INDEX_NONE;
            Fields[Index].bWorldFXRemoved = Fields[Index].bWorldFXRemoved
                || Removal.RemovedEffects.Find('ObjectID', Fields[Index].WorldFXID) != INDEX_NONE;
        }
    }
}

/** Report disappearance as expiry only on explicit removal of all three
 * witnessed effects. A missing object, caster, or tick alone is Unknown.
 */
private static function bool IsWitnessedRemoval(int EffectID, bool bRemovalRecorded)
{
    local XComGameState_Effect Instance;

    if (bRemovalRecorded)
        return true;
    Instance = XComGameState_Effect(`XCOMHISTORY.GetGameStateForObjectID(EffectID));
    return Instance != none && Instance.bRemoved;
}

/** Diagnose a previously observed cast. Pending means we revalidated the
 * active mechanism on this observation; all coordinates remain witnessed.
 */
private static function string DescribeField(int PlayerID, const out PinionsField Field,
    bool bSourceVisible, bool bPending, bool bHistoryDrained, out string Phase)
{
    local PinionsImpact Impact;
    local string Centers, Positions, Slots, Visibility;

    Phase = "unknown";
    if (Field.ResultHistory > 0)
        Phase = "resolved";
    else if (bHistoryDrained && IsWitnessedRemoval(Field.DelayID, Field.bDelayRemoved)
        && IsWitnessedRemoval(Field.MarkerID, Field.bMarkerRemoved)
        && IsWitnessedRemoval(Field.WorldFXID, Field.bWorldFXRemoved))
        Phase = "expired";
    else if (bPending)
        Phase = "pending";
    foreach Field.Impacts(Impact)
    {
        if (Centers != "")
        {
            Centers $= ";";
            Positions $= ";";
            Slots $= ",";
            Visibility $= ",";
        }
        Centers $= Impact.Tile.X $ "," $ Impact.Tile.Y $ "," $ Impact.Tile.Z;
        Positions $= Impact.Position.X $ "," $ Impact.Position.Y $ "," $ Impact.Position.Z;
        Slots $= string(Impact.Slot);
        Visibility $= string(class'X2TacticalVisibilityHelpers'.static.CanSquadSeeLocation(PlayerID, Impact.Tile));
    }
    return "|mechanism=blazing_pinions_world_fx|phase=" $ Phase
        $ "|source=" $ Field.SourceID $ "|source_visible=" $ string(bSourceVisible)
        $ "|cast_history=" $ Field.CastHistory $ "|result_history=" $ Field.ResultHistory
        $ "|declared_centers=" $ Field.ExpectedCount $ "|observed_centers=" $ Field.Impacts.Length
        $ "|center_slots=" $ Slots $ "|center_tiles=" $ Centers
        $ "|center_world_xyz=" $ Positions $ "|center_visible=" $ Visibility;
}

/** Merge newly visible positions for the same cast, preserving any already
 * witnessed positions that temporarily enter fog. Unseen positions stay out.
 */
private static function MergeImpacts(const out PinionsField Fresh, out PinionsField Prior)
{
    local PinionsImpact Impact;

    foreach Fresh.Impacts(Impact)
    {
        if (Prior.Impacts.Find('Slot', Impact.Slot) == INDEX_NONE)
            Prior.Impacts.AddItem(Impact);
    }
}

/** Revalidate public casts in this snapshot. Inspect at most 128 references,
 * 32 distinct enemies and eight impact points per cast. Track four fields.
 */
private function CaptureVisibleCasts(int PlayerID, int HistoryIndex,
    const out array<StateObjectReference> VisibleEnemies, out array<int> ActiveMarkers)
{
    local XComGameState_Unit Source;
    local PinionsField Fresh, Prior;
    local array<int> SeenSources;
    local int Index, Existing, SourceID;

    for (Index = 0; Index < Min(128, VisibleEnemies.Length) && SeenSources.Length < 32; ++Index)
    {
        SourceID = VisibleEnemies[Index].ObjectID;
        if (SeenSources.Find(SourceID) != INDEX_NONE)
            continue;
        SeenSources.AddItem(SourceID);
        Source = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(SourceID));
        if (!ReadVisibleCast(PlayerID, Source, HistoryIndex, Fresh))
            continue;
        Existing = Fields.Find('MarkerID', Fresh.MarkerID);
        if (Existing != INDEX_NONE)
        {
            Prior = Fields[Existing];
            MergeImpacts(Fresh, Prior);
            Fields[Existing] = Prior;
        }
        else if (Fields.Length < 4)
            Fields.AddItem(Fresh);
        else
            continue;
        ActiveMarkers.AddItem(Fresh.MarkerID);
    }
}

/** Read one committed observation. Bound discovery to 32 seen enemies, four
 * tracked casts and eight points per cast. Report only changes since the last
 * observation. On an epoch break no stale coordinates are returned.
 */
function Observe(int PlayerID, int DrainedThrough, const out array<StateObjectReference> VisibleEnemies,
    out array<string> Reports)
{
    local XComGameStateHistory History;
    local XComWorldData World;
    local XComGameState Frame;
    local PinionsField Field;
    local array<int> ActiveMarkers;
    local int HistoryIndex, Index;
    local string Report, Phase;

    Reports.Length = 0;
    History = `XCOMHISTORY;
    World = `XWORLD;
    if (!IsWitnessEpochCurrent())
    {
        if (Fields.Length > 0)
            Reports.AddItem("|mechanism=blazing_pinions_world_fx|phase=unknown|reason=epoch");
        Fields.Length = 0;
    }
    if (History == none || World == none || `TACTICALRULES == none
        || PlayerID <= 0 || PlayerID != `TACTICALRULES.GetLocalClientPlayerObjectID())
        return;
    HistoryIndex = History.GetCurrentHistoryIndex();
    Frame = History.GetGameStateFromHistory(HistoryIndex);
    if (Frame == none)
        return;
    CaptureVisibleCasts(PlayerID, HistoryIndex, VisibleEnemies, ActiveMarkers);
    for (Index = Fields.Length - 1; Index >= 0; --Index)
    {
        Field = Fields[Index];
        Report = DescribeField(PlayerID, Field,
            class'X2TacticalVisibilityHelpers'.static.CanSquadSeeTarget(PlayerID, Field.SourceID),
            ActiveMarkers.Find(Field.MarkerID) != INDEX_NONE, DrainedThrough == HistoryIndex, Phase);
        if (Report != Fields[Index].LastReport)
            Reports.AddItem(Report);
        Fields[Index].LastReport = Report;
        if (Phase == "resolved" || Phase == "expired")
            Fields.Remove(Index, 1);
    }
    if (History != `XCOMHISTORY || World != `XWORLD || History.GetCurrentHistoryIndex() != HistoryIndex
        || Frame != History.GetGameStateFromHistory(HistoryIndex))
    {
        Fields.Length = 0;
        Reports.Length = 0;
        Reports.AddItem("|mechanism=blazing_pinions_world_fx|phase=unknown|reason=frame_changed");
        return;
    }
    WitnessHistory = History;
    WitnessWorld = World;
    WitnessFrame = Frame;
}
