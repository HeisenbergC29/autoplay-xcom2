// #28 — support-only medical eligibility and native single-target geometry.
// Never constructs an ability/target, spends AP/charges or mutates UnitState.
// Any after-move range test is a read-only preview, NOT AA_Success after move.
class APX_MedicalApproach extends Object
    dependson(X2GameRuleset, X2TacticalGameRulesetDataStructures);

static function bool IsLiveSquadPatient(XComGameState_Unit Medic,
    XComGameState_Unit Patient)
{
    return Medic != none && Patient != none
        && Medic.ObjectID != Patient.ObjectID
        && Medic.GetTeam() == eTeam_XCom && Patient.GetTeam() == eTeam_XCom
        && Medic.GetAssociatedPlayerID() == Patient.GetAssociatedPlayerID()
        && Medic.IsFriendlyUnit(Patient)
        && !Patient.bRemoved && !Patient.bRemovedFromPlay
        && Patient.GetMyTemplate() != none
        && !Patient.GetMyTemplate().bIsCosmetic
        && Patient.IsAlive() && !Patient.IsIncapacitated()
        && !Patient.IsBleedingOut() && !Patient.IsBeingCarried()
        && Patient.GetCurrentStat(eStat_HP) > 0.0;
}

/** Read the matching declared damage types for the general removal bonus.
 * Direct healing scores poison separately, using the confirmed effect and removal declaration.
 */
static function bool HasRemovableEffect(XComGameState_Ability Ability,
    XComGameState_Unit Patient, optional name ExcludedType)
{
    local X2AbilityTemplate Template;
    local X2Effect Effect;
    local X2Effect_RemoveEffectsByDamageType Removal;
    local name DamageType;

    if (Ability == none || Patient == none)
        return false;
    Template = Ability.GetMyTemplate();
    if (Template == none)
        return false;
    foreach Template.AbilityTargetEffects(Effect)
    {
        Removal = X2Effect_RemoveEffectsByDamageType(Effect);
        if (Removal == none)
            continue;
        foreach Removal.DamageTypesToRemove(DamageType)
        {
            if (ExcludedType != '' && DamageType == ExcludedType)
                continue;
            if (Patient.IsUnitAffectedByDamageType(DamageType))
                return true;
        }
    }
    return false;
}

/** Read a standard target-side poison removal declaration without invoking any delegate.
 * The stock relevance check succeeds when the confirmed poison type affects the patient.
 */
private static function bool DeclaresPoisonRemoval(X2AbilityTemplate Template)
{
    local X2Effect Effect;
    local X2Effect_RemoveEffectsByDamageType Removal;
    local delegate<X2Effect.ApplyChanceCheck> StandardRelevance;

    if (Template == none || Template.AbilityToHitCalc == none
        || Template.AbilityToHitCalc.Class != class'X2AbilityToHitCalc_DeadEye')
        return false;
    foreach Template.AbilityTargetEffects(Effect)
    {
        Removal = X2Effect_RemoveEffectsByDamageType(Effect);
        if (Removal == none || Removal.Class != class'X2Effect_RemoveEffectsByDamageType'
            || Removal.bCheckSource || !Removal.bCleanse || !Removal.bApplyOnHit
            || Removal.TargetConditions.Length > 0 || Removal.DamageTypes.Length > 0
            || Removal.ApplyChance != 0 || Removal.MinStatContestResult != 0 || Removal.MaxStatContestResult != 0
            || Removal.DamageTypesToRemove.Find('Poison') == INDEX_NONE)
            continue;
        StandardRelevance = Removal.DamageTypesRelevant;
        if (Removal.ApplyChanceFn == none || Removal.ApplyChanceFn == StandardRelevance)
            return true;
    }
    return false;
}

/** Match a certain removal declaration to one current, active poison effect on the patient.
 * The clock reader revalidates liveness in the same frame; neither clock nor damage enters the score.
 */
static function bool HasConfirmedPoisonRemoval(XComGameStateHistory History,
    XComGameState_Ability Ability, XComGameState_Unit Patient)
{
    local int HistoryIndex, PoisonID, Remaining;
    local name ClockUnit;

    if (History == none || Ability == none || Patient == none)
        return false;
    HistoryIndex = History.GetCurrentHistoryIndex();
    if (!DeclaresPoisonRemoval(Ability.GetMyTemplate())
        || History.GetGameStateForObjectID(Ability.ObjectID, eReturnType_Reference, HistoryIndex) != Ability
        || History.GetGameStateForObjectID(Patient.ObjectID, eReturnType_Reference, HistoryIndex) != Patient)
        return false;
    PoisonID = 0;
    if (!class'APX_UnitStats'.static.ReadActivePoisonEffect(History, HistoryIndex, Patient.ObjectID, PoisonID)
        || PoisonID <= 0)
        return false;
    Remaining = 0;
    ClockUnit = 'unknown';
    return class'APX_UnitStats'.static.ReadActivePoisonClock(
        History, HistoryIndex, Patient.ObjectID, PoisonID, Remaining, ClockUnit);
}

static function bool HasUsefulNeed(XComGameState_Ability Ability,
    XComGameState_Unit Patient)
{
    if (Ability == none || Patient == none || !Patient.IsAlive()
        || Patient.IsBleedingOut() || Patient.bRemovedFromPlay)
        return false;
    return Patient.GetCurrentStat(eStat_HP) < Patient.GetMaxStat(eStat_HP)
        || HasRemovableEffect(Ability, Patient);
}

// Only the 3 source-audited abilities, with stock native single-target
// constraints. CanActivateAbility performs actual shooter AP/cooldown/charge
// checks independently of a currently missing target/out-of-range target.
// TargetConditions test ACTUAL patient state (not fabricated after-move state).
static function bool IsReadyForApproach(XComGameState_Unit Medic,
    XComGameState_Unit Patient, XComGameState_Ability Ability)
{
    local X2AbilityTemplate Template;
    local X2AbilityTarget_Single Single;
    local name AbilityName;

    if (!IsLiveSquadPatient(Medic, Patient) || Ability == none
        || Ability.OwnerStateObject.ObjectID != Medic.ObjectID
        || !Medic.IsAbleToAct() || !HasUsefulNeed(Ability, Patient)
        || !Ability.IsAbilityInputTriggered() || Ability.IsAbilityFreeAiming())
        return false;
    AbilityName = Ability.GetMyTemplateName();
    if (AbilityName != 'MedikitHeal' && AbilityName != 'NanoMedikitHeal'
        && AbilityName != 'GremlinHeal')
        return false;
    Template = Ability.GetMyTemplate();
    if (Template == none || Template.Hostility != eHostility_Defensive
        || Template.AbilityMultiTargetStyle != none)
        return false;
    Single = X2AbilityTarget_Single(Template.AbilityTargetStyle);
    if (Single == none || Single.Class != class'X2AbilityTarget_Single')
        return false;
    // Medikit and Gremlin use separate actual ammo/charge cost templates.
    // The non-targeted CanActivateAbility includes the real cost and cooldown.
    return Ability.CanActivateAbility(Medic) == 'AA_Success'
        && Template.CheckTargetConditions(Ability, Medic, Patient) == 'AA_Success';
}

// Check the native cache NOW. An already available heal is an action to
// compare in CombatPlanner, not a reason to waste an AP repositioning.
static function bool HasNativeTargetNow(XComGameState_Unit Medic,
    XComGameState_Unit Patient, XComGameState_Ability Ability)
{
    local GameRulesCache_Unit Cache;
    local AvailableAction Action;
    local AvailableTarget Target;

    if (Medic == none || Patient == none || Ability == none || `TACTICALRULES == none
        || !`TACTICALRULES.GetGameRulesCache_Unit(Medic.GetReference(), Cache))
        return false;
    foreach Cache.AvailableActions(Action)
    {
        if (Action.AvailableCode != 'AA_Success'
            || Action.AbilityObjectRef.ObjectID != Ability.ObjectID)
            continue;
        foreach Action.AvailableTargets(Target)
        {
            if (Target.PrimaryTarget.ObjectID == Patient.ObjectID)
                return true;
        }
    }
    return false;
}

// An already legal URGENT heal for any own squadmate should not be
// displaced by speculative repositioning. Minor scratches still compete
// fairly with an approach to a dying teammate instead of vetoing it.
// Read only the native actions CombatPlanner can actually dispatch.
static function bool HasUrgentNativeHealNow(XComGameState_Unit Medic)
{
    local GameRulesCache_Unit Cache;
    local AvailableAction Action;
    local AvailableTarget Target;
    local XComGameState_Ability Ability;
    local XComGameState_Unit Patient;
    local name AbilityName;
    local int Scanned, TargetChecks;

    if (Medic == none || `TACTICALRULES == none
        || !`TACTICALRULES.GetGameRulesCache_Unit(Medic.GetReference(), Cache))
        return true; // Incomplete native data cannot justify speculative movement.
    foreach Cache.AvailableActions(Action)
    {
        if (++Scanned > 80)
            return true; // Incomplete scan: do not propose a speculative move.
        if (Action.AvailableCode != 'AA_Success' || !Action.bInputTriggered
            || Action.bFreeAim)
            continue;
        Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(
            Action.AbilityObjectRef.ObjectID));
        if (Ability == none || Ability.OwnerStateObject.ObjectID != Medic.ObjectID)
            continue;
        AbilityName = Ability.GetMyTemplateName();
        if (AbilityName != 'MedikitHeal' && AbilityName != 'NanoMedikitHeal'
            && AbilityName != 'GremlinHeal')
            continue;
        foreach Action.AvailableTargets(Target)
        {
            if (++TargetChecks > 128)
                return true;
            Patient = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(
                Target.PrimaryTarget.ObjectID));
            if (Patient != none && Patient.IsAlive()
                && !Patient.IsIncapacitated() && !Patient.IsBleedingOut()
                && !Patient.bRemoved && !Patient.bRemovedFromPlay
                && Patient.GetTeam() == eTeam_XCom
                && Patient.GetAssociatedPlayerID() == Medic.GetAssociatedPlayerID()
                && Medic.IsFriendlyUnit(Patient)
                && HasUsefulNeed(Ability, Patient)
                && (Patient.GetCurrentStat(eStat_HP)
                    <= Patient.GetMaxStat(eStat_HP) * 0.45
                    || (Patient.IsPoisoned()
                        && HasRemovableEffect(Ability, Patient))))
                return true;
        }
    }
    return false;
}

// The budget lives in Controller.MakeDecision and is passed by reference
// through every medic. It is never replenished for another soldier.
static function int RemainingApproachSamples(int RemainingSamples)
{
    return Max(0, RemainingSamples - 1);
}

static function bool CanProposeApproach(bool bUrgentSquadHealAvailable,
    int RemainingSamples)
{
    return !bUrgentSquadHealAvailable && RemainingSamples > 0;
}

// Read the existing local roster once per decision, without updating it.
// Missing/truncated data conservatively keeps normal native action selection.
static function bool HasUrgentSquadHealNow(int PlayerID)
{
    local XComGameState_Player PlayerState;
    local XGPlayer PlayerVisualizer;
    local XGSquad Squad;
    local XGUnit Member;
    local XComGameState_Unit Medic;
    local int Count, Index;

    if (`XCOMHISTORY == none || `TACTICALRULES == none
        || PlayerID != `TACTICALRULES.GetLocalClientPlayerObjectID())
        return true;
    PlayerState = XComGameState_Player(`XCOMHISTORY.GetGameStateForObjectID(PlayerID));
    if (PlayerState == none || PlayerState.GetTeam() != eTeam_XCom)
        return true;
    PlayerVisualizer = XGPlayer(PlayerState.GetVisualizer());
    if (PlayerVisualizer == none || PlayerVisualizer.ObjectID != PlayerID
        || PlayerVisualizer.m_kSquad == none)
        return true;
    Squad = PlayerVisualizer.m_kSquad;
    if (Squad.m_kPlayer != PlayerVisualizer)
        return true;
    Count = Squad.GetNumMembers();
    if (Count <= 0 || Count > 24)
        return true;
    for (Index = 0; Index < Count; ++Index)
    {
        Member = Squad.GetMemberAt(Index);
        if (Member == none || Member.ObjectID <= 0)
            return true;
        Medic = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Member.ObjectID));
        if (Medic == none || Medic.GetMyTemplate() == none)
            return true;
        if (Medic.GetAssociatedPlayerID() != PlayerID || Medic.GetTeam() != eTeam_XCom
            || !Medic.IsAlive() || Medic.IsIncapacitated() || Medic.IsBleedingOut()
            || Medic.bRemoved || Medic.bRemovedFromPlay || Medic.GetMyTemplate().bIsCosmetic
            || !Medic.IsAbleToAct())
            continue;
        if (HasUrgentNativeHealNow(Medic))
            return true;
    }
    return false;
}

// Gremlin's remote/global target style may have -1 unlimited range.
// Without a finite range, moving towards the patient has no proven benefit:
// reject an invented geometric goal. The game's native RemoteTile validator
// remains the final read-only geometry check for finite-range variants.
static function bool CanTreatFromTile(XComGameState_Unit Medic,
    XComGameState_Unit Patient, XComGameState_Ability Ability, TTile Tile)
{
    local X2AbilityTarget_Single Single;
    local float HitRange;
    local vector Proposed, PatientLocation;

    // Caller has already checked real shooter charges/cooldown/AP and
    // patient target conditions once before bounded reachable sampling.
    if (!IsLiveSquadPatient(Medic, Patient) || Ability == none
        || Ability.OwnerStateObject.ObjectID != Medic.ObjectID || `XWORLD == none)
        return false;
    Single = X2AbilityTarget_Single(Ability.GetMyTemplate().AbilityTargetStyle);
    if (Single == none)
        return false;
    HitRange = Single.GetHitRange(Ability);
    if (HitRange < 0.0)
        return false; // unlimited native remote heal: no finite-range approach.
    Proposed = `XWORLD.GetPositionFromTileCoordinates(Tile);
    PatientLocation = `XWORLD.GetPositionFromTileCoordinates(Patient.TileLocation);
    return VSizeSq(Proposed - PatientLocation) <= Square(HitRange)
        && Single.ValidatePrimaryTargetOptionFromRemoteLocation(
            Medic, Tile, Patient);
}

/** Score legal healing and removal for this patient, including status-only treatment at full HP.
 * The poison premium requires a confirmed match to the ability's removal declaration.
 */
static function float ScoreUsefulHealing(float BaseHealthScore, bool bRelevantEffect,
    bool bRemovesPoison, bool bBleeding, optional bool bInvalidPatient)
{
    // Effect removal must never revive ScoreMedical's hard patient vetoes.
    if (bBleeding || bInvalidPatient)
        return -10000.0;
    if (!bRelevantEffect)
        return BaseHealthScore;
    if (BaseHealthScore <= -1000.0)
    {
        if (bRemovesPoison)
            return 170.0;
        return 105.0;
    }
    if (bRemovesPoison)
        return BaseHealthScore + 55.0;
    return BaseHealthScore + 25.0;
}

/** Reserve a final stock treatment for larger wounds during quiet travel.
 * A medikit spends item ammo. The GREMLIN uses shared ability charges.
 * Preserve detoxification, stabilization, urgent scores and threatened patients. */
static function float PreserveLastTreatment(XComGameState_Ability Heal,
    XComGameState_Unit Patient, float Value, int Threats)
{
    local XComGameState_Item Kit;
    local name Kind;
    local float HP, Maximum;

    if (Heal == none || Patient == none || Value <= 2.0 || Value > 32.0
        || (Threats > 0 && class'APX_MissionPlanner'.static.HasCombatThreats(Patient))
        || Patient.IsBleedingOut() || HasRemovableEffect(Heal, Patient))
        return Value;
    Kind = Heal.GetMyTemplateName();
    if (Kind == 'GremlinHeal')
    {
        if (Heal.GetCharges() != 1)
            return Value;
    }
    else if (Kind == 'MedikitHeal' || Kind == 'NanoMedikitHeal')
    {
        Kit = Heal.GetSourceWeapon();
        if (Kit == none || Kit.bRemoved || Kit.ObjectID != Heal.SourceWeapon.ObjectID || Kit.Ammo != 1)
            return Value;
    }
    else
        return Value;
    HP = Patient.GetCurrentStat(eStat_HP);
    Maximum = Patient.GetMaxStat(eStat_HP);
    if (Maximum > HP && Maximum - HP <= 3.0 && HP > 0.5 * Maximum)
        return 1.0;
    return Value;
}

static function float ScoreMedicalApproach(bool bTreatAfterBlue,
    bool bBleeding, float PatientHealthFraction, bool bRemovablePoison,
    float Progress, float CurrentRisk, float DestinationRisk,
    float MedicHealthFraction, float PathCost, float Spacing)
{
    local float Value, Increase;

    // Never treat a guessed second-turn future medical target as legal NOW.
    if (!bTreatAfterBlue || bBleeding || Progress < 0.5)
        return -10000.0;
    if (PatientHealthFraction <= 0.0 || (PatientHealthFraction >= 1.0 && !bRemovablePoison))
        return -10000.0;
    Increase = FMax(0.0, DestinationRisk - CurrentRisk);
    Value = 78.0;
    if (PatientHealthFraction <= 0.45)
        Value = 210.0;
    if (bRemovablePoison)
        Value += 48.0;
    Value += FMin(18.0, FMax(0.0, Progress) * 3.0)
        + (1.0 - FClamp(PatientHealthFraction, 0.0, 1.0)) * 30.0;
    Value -= DestinationRisk * 0.35 + Increase * 2.0
        + FMax(0.0, PathCost) * 0.35
        + FMax(0.0, Spacing) * 1.2;
    if (MedicHealthFraction < 0.5 && Increase > 0.0)
        Value -= 80.0;
    return Value;
}

/** Identify a living local carrier with at least one funded medical use.
 * Ownership and charges alone never authorize treatment of a patient.
 */
static function bool CarriesTreatment(XComGameState_Unit Soldier)
{
    local StateObjectReference Ref;
    local XComGameState_Ability Heal;
    local XComGameState_Item Kit;

    foreach Soldier.Abilities(Ref)
    {
        Heal = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
        if (Heal == none || Heal.bRemoved || Heal.OwnerStateObject.ObjectID != Soldier.ObjectID)
            continue;
        if (Heal.GetMyTemplateName() == 'GremlinHeal' && Heal.GetCharges() > 0)
            return true;
        if (Heal.GetMyTemplateName() != 'MedikitHeal' && Heal.GetMyTemplateName() != 'NanoMedikitHeal')
            continue;
        Kit = Heal.GetSourceWeapon();
        if (Kit != none && !Kit.bRemoved && Kit.Ammo > 0 && Kit.ObjectID == Heal.SourceWeapon.ObjectID)
            return true;
    }
    return false;
}

/** Give sole medical coverage a modest priority in otherwise close Aid choices. */
static function bool HasLastKit(XComGameState_Unit Soldier)
{
    local XComGameState_Unit Ally;

    if (Soldier == none || `XCOMHISTORY == none || !CarriesTreatment(Soldier))
        return false;
    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Ally)
    {
        if (Ally != Soldier && class'APX_SquadPlanner'.static.IsLocalSoldier(Ally, Soldier.GetAssociatedPlayerID())
            && CarriesTreatment(Ally))
            return false;
    }
    return true;
}

/** Distinguish an existing extraction point from one in current reach.
 * Carrying changes mobility. Only the next native cache can confirm the
 * actual trip, so a pre-pickup estimate never launches a movement.
 */
static function string EvacReach(XComGameState_Unit Soldier)
{
    local XComGameState_EvacZone Zone;
    local XGUnit Visualizer;
    local TTile Low, High, Tile;
    local int FloorFlag, X, Y, Z;

    Zone = class'XComGameState_EvacZone'.static.GetEvacZone(eTeam_XCom);
    if (Zone == none)
        return "no_zone";
    if (Zone.IsUnitInEvacZone(Soldier))
        return "inside";
    Visualizer = XGUnit(Soldier.GetVisualizer());
    if (Visualizer == none || Visualizer.m_kReachableTilesCache == none)
        return "unknown";
    Visualizer.m_kReachableTilesCache.UpdateTileCacheIfNeeded();
    class'XComGameState_EvacZone'.static.GetEvacMinMax(Zone.CenterLocation, Low, High);
    if (High.X - Low.X > 8 || High.Y - Low.Y > 8 || High.Z - Low.Z > 2)
        return "unknown";
    for (Z = Low.Z; Z <= High.Z; ++Z)
    {
        for (Y = Low.Y; Y <= High.Y; ++Y)
        {
            for (X = Low.X; X <= High.X; ++X)
            {
                Tile.X = X;
                Tile.Y = Y;
                Tile.Z = Z;
                if (Visualizer.m_kReachableTilesCache.IsTileReachable(Tile)
                    && class'X2TargetingMethod_EvacZone'.static.ValidateEvacTile(Tile, FloorFlag, Zone.bMissionPlaced))
                    return "in_cache";
            }
        }
    }
    return "outside_cache";
}

/** Describe the earliest supported care for each bleeding teammate.
 * A missing safe sampled approach is not proof every path is blocked.
 */
static function RecordRescueWindow(APX_MissionRecorder Recorder, XComGameState_Unit Soldier, int ApproachID)
{
    local XComGameState_Unit Patient;
    local XComGameState_Ability Tool, Carry;
    local string Care, Extraction;
    local int Turns;

    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Patient)
    {
        if (!class'APX_CombatPlanner'.static.IsRescuePatient(Soldier, Patient))
            continue;
        Turns = Patient.GetBleedingOutTurnsRemaining();
        Tool = class'APX_CombatPlanner'.static.GetReadyStabilizeAbility(Soldier, Patient);
        if (Tool == none)
            Care = "no_ready_tool";
        else if (HasNativeTargetNow(Soldier, Patient, Tool))
            Care = "now";
        else if (Patient.ObjectID == ApproachID)
            Care = "approach_recheck";
        else if (Turns <= 1)
            Care = "no_confirmed_route_in_time";
        else
            Care = "no_selected_route";
        Carry = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Soldier.FindAbility('CarryUnit').ObjectID));
        Extraction = EvacReach(Soldier);
        Recorder.Marker("rescue_window", "unit=" $ Soldier.ObjectID @ "patient=" $ Patient.ObjectID
            @ "turns=" $ Turns @ "stabilize=" $ Care @ "evac=" $ Extraction
            @ "carry_now=" $ string(HasNativeTargetNow(Soldier, Patient, Carry)));
    }
}
