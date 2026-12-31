// Evaluates legal, player-visible actions. Never changes unit state or grants AP.
class APX_CombatPlanner extends Object config(AutoplayXCom2)
    dependson(X2GameRuleset, XComGameState_Ability, X2TacticalGameRulesetDataStructures);

var config array<name> AttackAbilities;
var config array<name> HealAbilities;
var config array<name> StabilizeAbilities;
var config array<name> ReloadAbilities;
var config array<name> OverwatchAbilities;
var config array<name> HunkerAbilities;
var config array<name> SupportAbilities;
var config int MinimumHitChance;
var config float EmergencyHealthFraction;

/** Local to one native patient check. Zero-initialized by ScoreRevivalTarget.
 * Only formatted scalar observations leave this class.
 */
struct RevivalRecovery
{
    var bool bUnconscious, bPanicked, bDazed, bDisoriented;
    var int BeforeAP, UnlockedAP, DazeAP, RefillAP, UsableAP;
    var float StatRelief;
};

/** Per-target observation. No references or estimates escape this scan. */
struct StasisThreat
{
    var int UnitID;
    var float Value, Risk, Damage, Health, Shield;
    var bool bPartial;
};

/** Keep the best ordinary candidate in native scan order. Only the supported
 * paid partial reload bonus can differ between the two comparisons.
 */
private static function KeepOrdinaryAction(AvailableAction Candidate, int CandidateTarget,
    float CandidateScore, out AvailableAction OrdinaryAction, out int OrdinaryTarget,
    out float OrdinaryScore)
{
    if (CandidateScore > OrdinaryScore)
    {
        OrdinaryAction = Candidate;
        OrdinaryTarget = CandidateTarget;
        OrdinaryScore = CandidateScore;
    }
}

/**
 * Add only compound exposure beyond ordinary path risk. Count each other
 * visible attacker once, separately from a new group or the selected target.
 * The 18/12/18 points are preferences, never predicted damage or path proof.
 */
private static function float ScoreLanding(XComGameState_Unit Soldier, XComGameState_Unit Target,
    TTile Tile, const out array<StateObjectReference> VisibleEnemies,
    APX_ExplosiveCoverKnowledge Snapshot, out string Detail)
{
    local StateObjectReference Ref;
    local XComGameState_Unit Enemy;
    local array<int> Seen;
    local int Witness, OtherLevel, BlastID, FloorRisk, WorldCount;
    local float Penalty;

    if (VisibleEnemies.Length > 64)
        return 0.0;
    foreach VisibleEnemies(Ref)
    {
        if (Ref.ObjectID <= 0 || Ref.ObjectID == Target.ObjectID || Seen.Find(Ref.ObjectID) != INDEX_NONE)
            continue;
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
        if (Enemy == none || Enemy.ObjectID != Ref.ObjectID || Enemy.bRemoved || !Enemy.IsMeleeOnly()
            || !IsVisibleHostile(Soldier, Enemy, VisibleEnemies))
            continue;
        Witness = class'APX_ConeTerrain'.static.LandingWitness(Enemy, Tile);
        if (Witness <= 0)
            continue;
        Seen.AddItem(Ref.ObjectID);
        if (Witness == 2)
            ++WorldCount;
        if (Enemy.TileLocation.Z != Tile.Z)
            ++OtherLevel;
    }
    if (Seen.Length == 0)
        return 0.0;
    if (Seen.Length >= 2)
        Penalty = 18.0;
    Penalty += class'APX_MissionPlanner'.static.LandingSupportCost(Soldier, Tile);
    if (WorldCount > 0)
    {
        if (`XWORLD.TileHasFloorThatIsDestructible(Tile))
        {
            FloorRisk = 1;
            Penalty += class'APX_ConeTerrain'.static.DropCost(Soldier, Tile);
        }
        BlastID = class'APX_ExplosiveCoverKnowledge'.static.PossibleBlastSource(Soldier, Tile, Snapshot);
        // An area strike can destroy adjacent scenery even on a direct
        // miss. No hostile direct-fire offer is required for this hazard.
        if (BlastID == 0)
            BlastID = class'APX_ConeTerrain'.static.AdjacentBlast(Tile);
        if (BlastID > 0)
            Penalty += class'APX_ConeTerrain'.static.BlastCost(WorldCount,
                Soldier.GetCurrentStat(eStat_HP) + Soldier.GetCurrentStat(eStat_ShieldHP));
    }
    Detail = Detail @ "landing_xy=" $ Seen.Length @ "other_level=" $ OtherLevel
        @ "world_sources=" $ WorldCount @ "floor_risk=" $ FloorRisk @ "blast_candidate=" $ BlastID
        @ "landing_penalty=" $ Penalty;
    return Penalty;
}

/** Price the added group in ranking points. A surviving primary enemy raises
 * simultaneous pressure. Its elimination value is already in the attack score.
 * Own standard AP discounts the exposure without promising a follow-up shot.
 */
static function float AdditionalMeleeRiskPenalty(float GroupStrength, float SquadWounds,
    int ResponsePoints, float KillChance)
{
    return FClamp(22.0 * GroupStrength
        * (1.0 + 0.6 * FClamp(SquadWounds, 0.0, 1.0) + 0.25 * (1.0 - FClamp(KillChance, 0.0, 1.0)))
        / (1.0 + 0.12 * float(Clamp(ResponsePoints, 0, 8))), 0.0, 160.0);
}

/** Read current wounds and response AP from own units only. Count positively
 * projected attacker points and actual standard points on acting squadmates.
 * Unsupported costs provide no credit and AP is not evidence of a legal shot.
 */
static function float ReadMeleeSquadWounds(XComGameState_Unit Attacker,
    XComGameState_Ability Ability, out int ResponsePoints)
{
    local XComGameState_Unit Ally;
    local array<name> RetainedPoints;
    local name PointType;
    local int Members, PlayerID;
    local float Wounds, Fraction, AttackerWounds;

    ResponsePoints = 0;
    if (Attacker == none || `XCOMHISTORY == none || Attacker.GetAssociatedPlayerID() <= 0)
        return 0.0;
    PlayerID = Attacker.GetAssociatedPlayerID();
    if (class'APX_ActionEconomy'.static.ProjectAfterAction(Ability, Attacker, RetainedPoints))
    {
        foreach RetainedPoints(PointType)
        {
            if (PointType == 'standard')
                ++ResponsePoints;
        }
    }
    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Ally)
    {
        if (Ally == none || Ally.GetAssociatedPlayerID() != PlayerID || Ally.GetTeam() != eTeam_XCom
            || !Ally.IsAlive() || Ally.bRemoved || Ally.bRemovedFromPlay || Ally.IsCivilian()
            || Ally.GetMyTemplate() == none || Ally.GetMyTemplate().bIsCosmetic)
            continue;
        if (Members >= 24)
            break;
        ++Members;
        Fraction = 1.0 - FClamp(Ally.GetCurrentStat(eStat_HP) / FMax(1.0, Ally.GetMaxStat(eStat_HP)), 0.0, 1.0);
        Wounds += Fraction;
        if (Ally == Attacker)
            AttackerWounds = Fraction;
        else if (Ally.IsAbleToAct())
            ResponsePoints += Clamp(Ally.NumActionPoints('standard'), 0, 2);
    }
    return FMax(AttackerWounds, Wounds / float(Max(1, Members)));
}

/** Translate one proven geometric contact into a soft score adjustment.
 * Missing group facts remain explicit. A preceding patrol approach is
 * evidence about past movement and cannot erase the exposure on this path.
 */
static function float ScoreAdditionalMeleeRisk(XComGameState_Unit Soldier, XComGameState_Ability Ability,
    int GroupID, int HistoryIndex, int VerifiedPatrolGroupID, const out array<StateObjectReference> ContactUnits,
    float KillChance, out string Detail)
{
    local int VerifiedMembers, RosterSize, ResponsePoints;
    local float Strength, Wounds, Penalty;

    Strength = class'APX_ContactEnvelope'.static.ReadMeleeGroupStrength(Soldier,
        GroupID, ContactUnits, HistoryIndex, VerifiedMembers, RosterSize);
    Detail = Detail @ "members_measured=" $ VerifiedMembers @ "roster_refs=" $ RosterSize;
    if (Strength <= 0.0)
    {
        Detail = Detail @ "group_strength=unknown";
        return 0.0;
    }
    Wounds = ReadMeleeSquadWounds(Soldier, Ability, ResponsePoints);
    Penalty = AdditionalMeleeRiskPenalty(Strength, Wounds, ResponsePoints, KillChance);
    if (VerifiedMembers < RosterSize)
        Detail = Detail @ "roster_coverage=partial";
    else
        Detail = Detail @ "roster_coverage=known";
    Detail = Detail @ "group_strength=" $ Strength @ "squad_wounds=" $ Wounds @ "response_standard_ap=" $ ResponsePoints
        @ "kill_chance=" $ KillChance @ "cost=" $ Penalty;
    if (class'APX_ContactEnvelope'.static.WasMeleeGroupApproaching(Soldier, GroupID, VerifiedPatrolGroupID, HistoryIndex))
        Detail = Detail @ "prior_patrol_advance=observed";
    else
        Detail = Detail @ "prior_patrol_advance=unconfirmed";
    return Penalty;
}

/** Rank legal actions once. In quiet travel also retain the full alternative
 * ranking without the conditional paid partial Reload premium. The caller
 * decides which winner to compare using its already planned own blue move.
 * A moving melee candidate may not finish inside a known active blast area.
 * The controller may supply one shared contact assessment for a native melee path.
 * TargetReview observes completed attack and Revival checks without influencing the ranking.
 * StasisEvidence reports the best qualified native target or the first rejected target.
 * StandingShots observes same-target alternatives independently of the recorder.
 * HunkerRecorder also receives gate or score observations during the main combat scan.
 */
static function bool ChooseAction(XComGameState_Unit UnitState,
    out AvailableAction Action, out int TargetIndex, out float Score,
    bool bSquadOverwatchSafe,
    optional bool bRecentContact, optional int BerserkerFocusTargetID,
    optional bool bBerserkerOpeningContact, optional int RangedFocusTargetID,
    optional bool bNativeBerserkerStrikeOnly, optional bool bRoutineReloadPolicy,
    optional out AvailableAction OrdinaryAction, optional out int OrdinaryTarget,
    optional out float OrdinaryScore, optional out int iConditionalPaidReload,
    optional APX_ExplosiveCoverKnowledge ExplosionSnapshot,
    optional const out array<StateObjectReference> ContactUnits,
    optional const out array<int> ObservedContactUnits, optional int ContactHistoryIndex,
    optional out int MeleeContactChecks, optional out int RemainingContactDetectors,
    optional out int RemainingContactTiles, optional out int RemainingContactLOS,
    optional out int AdditionalMeleeGroupID, optional int CivilianMargin = -1,
    optional int FinalCivilianThreatID, optional const out array<TTile> RescueCivilianTiles,
    optional out string MeleeContactEvidence, optional int VerifiedPatrolGroupID,
    optional out string StasisEvidence, optional APX_TargetAlternative TargetReview,
    optional APX_RegenerationChoice RegenReview, optional APX_StandingShot StandingShots,
    optional APX_AidExposure SharedPulls, optional APX_AidReview AidReview,
    optional APX_MissionRecorder HunkerRecorder, optional APX_PairOpening PairOpening,
    optional APX_CivilianDelay CivilianDelay)
{
    local XComGameStateHistory History;
    local GameRulesCache_Unit UnitCache;
    local AvailableAction Candidate, EmptyAction;
    local XComGameState_Ability Ability;
    local XComGameState_Unit TargetUnit;
    local XComGameState_Destructible ObjectiveTarget;
    local X2AbilityTemplate AbilityTemplate;
    local array<StateObjectReference> VisibleEnemies;
    local APX_AidExposure AidExposure;
    local APX_ShotOffers DirectShots;
    local array<StateObjectReference> AidContacts;
    local array<int> AidReactions;
    local array<TTile> ReadyExplosionBounds, MeleePath;
    local TTile AttackTile;
    local name AbilityName;
    local string AttackGate;
    local int Index, SelfIndex, RevivalPoints, RevivalCharges, RevivalPatientID;
    local float CandidateScore, MeleePenalty, RetainedAttackValue, KillChance, ContactPenalty;
    local float BestStasisEvidenceScore, BestDirectScore, DirectKillChance;
    local int ControlTargetID, DirectTargetID;
    local array<XComGameState_Unit> StasisSquad;
    local string StasisDetail;
    local int FollowUpAbilityID, FollowUpTargetID, BindMissChance;
    local bool bFound, bReadReadyExplosionBounds, bRemovesPoison;
    local int iConditionalCandidate;
    local string Detail, StasisTargetGate, RevivalGate, RevivalDetail;

    Action = EmptyAction;
    TargetIndex = INDEX_NONE;
    Score = -10000.0;
    OrdinaryAction = EmptyAction;
    OrdinaryTarget = INDEX_NONE;
    OrdinaryScore = -10000.0;
    iConditionalPaidReload = 0;
    AdditionalMeleeGroupID = 0;
    MeleeContactEvidence = "";
    StasisEvidence = "";
    BestStasisEvidenceScore = -10000.0;
    BestDirectScore = -10000.0;
    DirectTargetID = 0;
    DirectKillChance = 0.0;
    if (UnitState == none || !UnitState.IsAbleToAct() || `TACTICALRULES == none)
        return false;

    History = `XCOMHISTORY;
    if (!`TACTICALRULES.GetGameRulesCache_Unit(UnitState.GetReference(), UnitCache))
        return false;
    if (CivilianDelay != none && (UnitCache.UnitObjectRef.ObjectID != UnitState.ObjectID
        || UnitCache.LastUpdateHistoryIndex != ContactHistoryIndex))
        return false;
    if (AidReview != none)
        AidReview.ReadCache(UnitCache);
    if (StandingShots != none)
        StandingShots.BeginScan(UnitState.ObjectID, UnitCache, ContactHistoryIndex);

    // Player visibility includes a squadmate spotting a valid squadsight target.
    // Do not enumerate all hostile units in history to find hidden targets.
    class'X2TacticalVisibilityHelpers'.static.GetAllVisibleEnemiesForPlayer(
        UnitState.ControllingPlayer.ObjectID, VisibleEnemies);

    foreach UnitCache.AvailableActions(Candidate)
    {
        if (AidReview != none && Candidate.AbilityObjectRef.ObjectID == AidReview.AbilityID)
            AidReview.ReadOffer(Candidate);
        if (!Candidate.bInputTriggered || Candidate.AvailableCode != 'AA_Success'
            || Candidate.bFreeAim)
            continue;

        Ability = XComGameState_Ability(History.GetGameStateForObjectID(Candidate.AbilityObjectRef.ObjectID));
        if (Ability == none || Ability.OwnerStateObject.ObjectID != UnitState.ObjectID)
            continue;
        AbilityTemplate = Ability.GetMyTemplate();
        if (AbilityTemplate == none)
            continue;
        AbilityName = Ability.GetMyTemplateName();

        // #38b: stock Faceoff has a NATIVE, non-cursor, enemy-primary
        // plus additional-enemy target list. It must never use the
        // unvalidated free-aim/radius/cone solver. The helper checks the
        // ENTIRE list including any friendly, civilian or controlled target;
        // dispatch uses the untouched current native AvailableAction.
        if (AbilityName == 'Faceoff')
        {
            for (Index = 0; Index < Candidate.AvailableTargets.Length
                && Index < 16; ++Index)
            {
                CandidateScore = class'APX_NativeMultiTarget'.static.ScoreFaceoff(
                    UnitState, Ability, Candidate.AvailableTargets[Index],
                    VisibleEnemies);
                if (HunkerRecorder != none)
                    HunkerRecorder.RecordCombatCheck(UnitState, Ability, ContactHistoryIndex,
                        Index, "multi_gate", CandidateScore);
                if (TargetReview != none)
                    TargetReview.NoteAttackScore(Ability.ObjectID, Index, Candidate.AvailableTargets[Index],
                        CandidateScore, false, "multi_gate");
                if (bRoutineReloadPolicy && CandidateScore > -1000.0)
                    KeepOrdinaryAction(Candidate, Index, CandidateScore,
                        OrdinaryAction, OrdinaryTarget, OrdinaryScore);
                if (CandidateScore > Score && CandidateScore > -1000.0)
                {
                    Action = Candidate;
                    TargetIndex = Index;
                    Score = CandidateScore;
                    bFound = true;
                    iConditionalPaidReload = 0;
                }
            }
            continue;
        }

        // The player orders only the first entry. Its listener owns any follow-up.
        if (AbilityName == 'ChainShot' || AbilityName == 'Suppression' || AbilityName == 'Demolition'
            || AbilityName == 'Insanity')
        {
            if (UnitCache.UnitObjectRef.ObjectID != UnitState.ObjectID
                || UnitCache.LastUpdateHistoryIndex != ContactHistoryIndex)
                continue;
            Index = class'APX_NativeSkill'.static.BestSlot(UnitState, Ability, Candidate,
                VisibleEnemies, ContactHistoryIndex, HunkerRecorder, CandidateScore);
            if (Index == INDEX_NONE)
                continue;
            if (bRoutineReloadPolicy)
                KeepOrdinaryAction(Candidate, Index, CandidateScore, OrdinaryAction, OrdinaryTarget, OrdinaryScore);
            if (CandidateScore > Score)
            {
                Action = Candidate;
                TargetIndex = Index;
                Score = CandidateScore;
                bFound = true;
                iConditionalPaidReload = 0;
            }
            continue;
        }

        // Free-aim/radius/cone attacks need a separate collateral-damage solver.
        if (AbilityTemplate.AbilityMultiTargetStyle != none
            && !AbilityTemplate.AbilityMultiTargetStyle.IsA('X2AbilityMultiTarget_Volt')
            && !AbilityTemplate.AbilityMultiTargetStyle.IsA('X2AbilityMultiTarget_BurstFire'))
        {
            if (HunkerRecorder != none && default.AttackAbilities.Find(AbilityName) != INDEX_NONE)
                HunkerRecorder.RecordCombatCheck(UnitState, Ability, ContactHistoryIndex, INDEX_NONE, "unsupported_shape");
            continue;
        }

        if (default.AttackAbilities.Find(AbilityName) != INDEX_NONE)
        {
            // Share only the current native action's inputs across its legal slots.
            if (HunkerRecorder != none && Candidate.AvailableTargets.Length == 0)
                HunkerRecorder.RecordCombatCheck(UnitState, Ability, ContactHistoryIndex, INDEX_NONE, "no_targets");
            DirectShots = none;
            if ((AbilityName == 'StandardShot' || AbilityName == 'SniperStandardFire'
                || AbilityName == 'PistolStandardShot') && Candidate.AvailableTargets.Length > 0)
            {
                DirectShots = new class'APX_ShotOffers';
                DirectShots.BeginStandard(UnitState, Ability, UnitCache, ContactHistoryIndex, CivilianMargin);
            }
            for (Index = 0; Index < Candidate.AvailableTargets.Length; ++Index)
            {
                TargetUnit = XComGameState_Unit(History.GetGameStateForObjectID(
                    Candidate.AvailableTargets[Index].PrimaryTarget.ObjectID));
                if (TargetUnit != none)
                {
                    if (!IsVisibleHostile(UnitState, TargetUnit, VisibleEnemies)
                        || !AdditionalTargetsAreSafe(UnitState, Candidate.AvailableTargets[Index], VisibleEnemies))
                    {
                        if (HunkerRecorder != none)
                            HunkerRecorder.RecordCombatCheck(UnitState, Ability, ContactHistoryIndex,
                                Index, "visibility_or_safety");
                        if (TargetReview != none)
                            TargetReview.Reject(Ability.ObjectID, Index, "visibility_or_safety");
                        continue;
                    }
                    if (!HasRequiredMeleePath(UnitState, TargetUnit, AbilityTemplate,
                        VisibleEnemies, MeleePenalty, AttackTile, MeleePath))
                    {
                        if (HunkerRecorder != none)
                            HunkerRecorder.RecordCombatCheck(UnitState, Ability, ContactHistoryIndex,
                                Index, "melee_gate");
                        if (TargetReview != none)
                            TargetReview.Reject(Ability.ObjectID, Index, "melee_gate");
                        continue;
                    }
                    if (AttackTile != UnitState.TileLocation)
                    {
                        if (!bReadReadyExplosionBounds)
                        {
                            class'APX_ExplosiveCoverKnowledge'.static.ReadDecisionExplosionBounds(
                                UnitState, ReadyExplosionBounds, ExplosionSnapshot);
                            bReadReadyExplosionBounds = true;
                        }
                        if (class'APX_ExplosiveCoverKnowledge'.static.IsInReadyExplosionBounds(
                            AttackTile, ReadyExplosionBounds))
                        {
                            if (HunkerRecorder != none)
                                HunkerRecorder.RecordCombatCheck(UnitState, Ability, ContactHistoryIndex,
                                    Index, "blast_zone");
                            if (TargetReview != none)
                                TargetReview.Reject(Ability.ObjectID, Index, "blast_zone");
                            continue;
                        }
                    }
                    CandidateScore = ScoreAttack(Ability, Candidate.AvailableTargets[Index], TargetUnit, true,
                        CivilianMargin, TargetUnit.ObjectID == FinalCivilianThreatID,
                        CivilianMargin >= 0 && class'APX_CivilianRescueKnowledge'.static.IsNearRescueCivilian(
                            TargetUnit.TileLocation, RescueCivilianTiles), KillChance, BindMissChance, RegenReview, DirectShots, CivilianDelay, AttackGate);
                    CandidateScore -= MeleePenalty;
                    // Bonus only AFTER normal native legality, target safety,
                    // movement-melee checks and actual damage scoring. Only
                    // basic ranged shots on the one squad-visible target.
                    if (RangedFocusTargetID > 0
                        && TargetUnit.ObjectID == RangedFocusTargetID
                        && (AbilityName == 'StandardShot'
                            || AbilityName == 'PistolStandardShot'
                            || AbilityName == 'SniperStandardFire')
                        && CandidateScore > 5.0
                        && class'APX_RevealedFocus'.static.Qualifies(UnitState, TargetUnit, KillChance))
                        CandidateScore += class'APX_RevealedFocus'.static.LegalShotFocusBonus(
                            true, true, true, true,
                            TargetUnit.GetCurrentStat(eStat_HP)
                                / FMax(1.0, TargetUnit.GetMaxStat(eStat_HP)));
                    if (UnitState.GetMyTemplateName() == 'BerserkerMP'
                        && TargetUnit.ObjectID == BerserkerFocusTargetID)
                        CandidateScore += class'APX_BerserkerFocus'.static.FocusAttackBonus(
                            true, bBerserkerOpeningContact || bNativeBerserkerStrikeOnly,
                            UnitState.GetCurrentStat(eStat_HP)
                                / FMax(1.0, UnitState.GetMaxStat(eStat_HP)),
                            TargetUnit.GetCurrentStat(eStat_HP)
                                / FMax(1.0, TargetUnit.GetMaxStat(eStat_HP)));
                    // One otherwise competitive moving candidate shares the
                    // controller's existing route budgets. A positive result
                    // is a preference, not a new native targeting restriction.
                    if (MeleePath.Length > 1 && CandidateScore > 2.0 && CandidateScore > Score
                        && MeleeContactChecks > 0 && (CivilianMargin < 0 || CivilianMargin > 1)
                        && !class'APX_MissionPlanner'.static.HasActiveMissionDeadline()
                        && !class'APX_MissionPlanner'.static.HasBleedingSquadmate(UnitState)
                        && !class'APX_MissionPlanner'.static.ShouldEvacuate(UnitState))
                    {
                        --MeleeContactChecks;
                        AdditionalMeleeGroupID = class'APX_ContactEnvelope'.static.FindAdditionalMeleeContact(
                            UnitState, TargetUnit, MeleePath, ContactUnits, VisibleEnemies,
                            ObservedContactUnits, ContactHistoryIndex, RemainingContactDetectors,
                            RemainingContactTiles, RemainingContactLOS, MeleeContactEvidence);
                        Detail = "evidence=" $ MeleeContactEvidence @ "target=" $ TargetUnit.ObjectID
                            @ "raw_score=" $ CandidateScore;
                        if (AdditionalMeleeGroupID > 0)
                        {
                            ContactPenalty = ScoreAdditionalMeleeRisk(UnitState, Ability, AdditionalMeleeGroupID,
                                ContactHistoryIndex, VerifiedPatrolGroupID, ContactUnits, KillChance, Detail);
                            CandidateScore = class'APX_MissionPlanner'.static.ApplyConstructiveSoftPenalty(
                                CandidateScore, ContactPenalty);
                        }
                        ContactPenalty = ScoreLanding(UnitState, TargetUnit, AttackTile,
                            VisibleEnemies, ExplosionSnapshot, Detail);
                        if (ContactPenalty > 0.0)
                            CandidateScore = class'APX_MissionPlanner'.static.ApplyConstructiveSoftPenalty(
                                CandidateScore, ContactPenalty);
                        Detail = Detail @ "adjusted_score=" $ CandidateScore;
                        MeleeContactEvidence = Detail;
                    }
                    if (PairOpening != none && AttackTile == UnitState.TileLocation
                        && CandidateScore > 0.0 && !Ability.bRemoved
                        && Candidate.AvailableTargets[Index].AdditionalTargets.Length == 0
                        && (AbilityName == 'StandardShot' || AbilityName == 'PistolStandardShot'
                            || AbilityName == 'SniperStandardFire'))
                        PairOpening.NoteShot(UnitState, Candidate, Index, CandidateScore);
                    // Stasis needs the global best. The last soldier needs
                    // the best shot on the eventual moving strike's target.
                    if (StandingShots != none && MeleePath.Length > 1 && CandidateScore > Score
                        && CandidateScore > 2.0 && !Ability.bRemoved
                        && Candidate.AvailableTargets[Index].AdditionalTargets.Length == 0)
                        StandingShots.NoteStrike(Ability.ObjectID, Index, TargetUnit.ObjectID);
                    if (CandidateScore > -1000.0 && (CandidateScore > BestDirectScore || StandingShots != none)
                        && AttackTile == UnitState.TileLocation
                        && Candidate.AvailableTargets[Index].AdditionalTargets.Length == 0
                        && IsStasisComparisonShot(AbilityTemplate))
                    {
                        if (CandidateScore > BestDirectScore)
                        {
                            BestDirectScore = CandidateScore;
                            DirectTargetID = TargetUnit.ObjectID;
                            DirectKillChance = KillChance;
                        }
                        if (StandingShots != none && !Ability.bRemoved)
                            StandingShots.NoteShot(UnitState, Candidate, Index, CandidateScore, KillChance);
                    }
                    if (HunkerRecorder != none)
                        HunkerRecorder.RecordCombatCheck(UnitState, Ability, ContactHistoryIndex,
                            Index, AttackGate, CandidateScore);
                    if (TargetReview != none)
                        TargetReview.NoteAttackScore(Ability.ObjectID, Index, Candidate.AvailableTargets[Index],
                            CandidateScore, AttackTile != UnitState.TileLocation, "attack_gate", BindMissChance, DirectShots, KillChance);
                }
                else
                {
                    AttackTile = UnitState.TileLocation;
                    CandidateScore = ScoreObjectiveAttack(UnitState, Ability,
                        Candidate.AvailableTargets[Index], VisibleEnemies, AttackTile);
                    // Preserve objective priorities. Only a separate, current
                    // environmental offer may qualify an ordinary destructible.
                    if (CandidateScore <= -1000.0 && ExplosionSnapshot != none
                        && ExplosionSnapshot.Environment != none)
                        CandidateScore = ExplosionSnapshot.Environment.Evaluate(UnitState, Candidate, Index, VisibleEnemies);
                    // Keep a confirmed relay legal during the brief opening,
                    // but prefer a safe focused native punch if available.
                    if (bBerserkerOpeningContact
                        && UnitState.GetMyTemplateName() == 'BerserkerMP')
                    {
                        ObjectiveTarget = XComGameState_Destructible(History.GetGameStateForObjectID(
                            Candidate.AvailableTargets[Index].PrimaryTarget.ObjectID));
                        if (ObjectiveTarget != none && IsTransmitterRelay(ObjectiveTarget))
                            CandidateScore = class'APX_BerserkerFocus'.static.ContactRelayScore(
                                CandidateScore, true);
                    }
                    if (HunkerRecorder != none)
                        HunkerRecorder.RecordCombatCheck(UnitState, Ability, ContactHistoryIndex,
                            Index, "objective_gate", CandidateScore);
                    if (TargetReview != none)
                        TargetReview.NoteAttackScore(Ability.ObjectID, Index, Candidate.AvailableTargets[Index],
                            CandidateScore, AttackTile != UnitState.TileLocation, "objective_gate");
                }
                if (bRoutineReloadPolicy)
                    KeepOrdinaryAction(Candidate, Index, CandidateScore,
                        OrdinaryAction, OrdinaryTarget, OrdinaryScore);
                if (CandidateScore > Score)
                {
                    Action = Candidate;
                    TargetIndex = Index;
                    Score = CandidateScore;
                    bFound = CandidateScore > -1000.0;
                    iConditionalPaidReload = 0;
                }
            }
        }
        else if (default.HealAbilities.Find(AbilityName) != INDEX_NONE
            || default.StabilizeAbilities.Find(AbilityName) != INDEX_NONE)
        {
            for (Index = 0; Index < Candidate.AvailableTargets.Length; ++Index)
            {
                TargetUnit = XComGameState_Unit(History.GetGameStateForObjectID(
                    Candidate.AvailableTargets[Index].PrimaryTarget.ObjectID));
                CandidateScore = ScoreMedical(UnitState, TargetUnit,
                    default.StabilizeAbilities.Find(AbilityName) != INDEX_NONE);
                if (default.HealAbilities.Find(AbilityName) != INDEX_NONE
                    && TargetUnit != none && TargetUnit.IsAlive()
                    && !TargetUnit.IsBleedingOut()
                    && TargetUnit.GetTeam() == eTeam_XCom
                    && UnitState.GetAssociatedPlayerID() == TargetUnit.GetAssociatedPlayerID()
                    && UnitState.IsFriendlyUnit(TargetUnit))
                {
                    bRemovesPoison = class'APX_MedicalApproach'.static.HasConfirmedPoisonRemoval(
                        History, Ability, TargetUnit);
                    CandidateScore = class'APX_MedicalApproach'.static.ScoreUsefulHealing(
                        CandidateScore, bRemovesPoison
                            || class'APX_MedicalApproach'.static.HasRemovableEffect(Ability, TargetUnit, 'Poison'),
                        bRemovesPoison, TargetUnit.IsBleedingOut(),
                        TargetUnit.bRemoved || TargetUnit.bRemovedFromPlay);
                    CandidateScore = class'APX_MedicalApproach'.static.PreserveLastTreatment(
                        Ability, TargetUnit, CandidateScore, VisibleEnemies.Length);
                }
                CandidateScore = class'APX_ActionEconomy'.static.ScoreWithRetainedAttack(
                    UnitState, Ability, CandidateScore, VisibleEnemies,
                    FollowUpAbilityID, FollowUpTargetID, RetainedAttackValue, RangedFocusTargetID, CivilianMargin);
                if (HunkerRecorder != none)
                    HunkerRecorder.RecordCombatCheck(UnitState, Ability, ContactHistoryIndex,
                        Index, "medical_value", CandidateScore);
                if (bRoutineReloadPolicy)
                    KeepOrdinaryAction(Candidate, Index, CandidateScore,
                        OrdinaryAction, OrdinaryTarget, OrdinaryScore);
                if (CandidateScore > Score)
                {
                    Action = Candidate;
                    TargetIndex = Index;
                    Score = CandidateScore;
                    bFound = CandidateScore > -1000.0;
                    iConditionalPaidReload = 0;
                }
            }
        }
        else if (default.SupportAbilities.Find(AbilityName) != INDEX_NONE)
        {
            // Count only contacts for which the defense stat could matter.
            class'APX_AidTiming'.static.ReadContacts(UnitState, VisibleEnemies, AidContacts, AidReactions);
            AidExposure = none;
            if (AbilityName == 'AidProtocol' && Candidate.AvailableTargets.Length <= 16)
                AidExposure = class'APX_AidExposure'.static.Capture(UnitState, Ability, AidContacts, SharedPulls);
            if (PairOpening != none && AbilityName == 'AidProtocol')
                PairOpening.NoteAid(UnitState, Candidate, AidContacts, AidReactions, AidExposure);
            if (AidReview != none && AbilityName == 'AidProtocol')
                AidReview.BeginTargets(Ability.ObjectID, AidReactions.Find(INDEX_NONE) != INDEX_NONE);
            Index = BestSupportTarget(UnitState, Candidate, AbilityName, AidContacts, AidExposure, CandidateScore, AidReview);
            if (Index == INDEX_NONE && HunkerRecorder != none)
                HunkerRecorder.RecordCombatCheck(UnitState, Ability, ContactHistoryIndex, INDEX_NONE, "support_gate");
            if (Index != INDEX_NONE)
            {
                CandidateScore = class'APX_ActionEconomy'.static.ScoreWithRetainedAttack(
                    UnitState, Ability, CandidateScore, VisibleEnemies,
                    FollowUpAbilityID, FollowUpTargetID, RetainedAttackValue, RangedFocusTargetID, CivilianMargin);
                if (AidReview != none && AbilityName == 'AidProtocol')
                    AidReview.SelectRecipient(Index, FollowUpAbilityID, FollowUpTargetID, RetainedAttackValue, CandidateScore);
                if (HunkerRecorder != none)
                    HunkerRecorder.RecordCombatCheck(UnitState, Ability, ContactHistoryIndex,
                        Index, "support_gate", CandidateScore);
                if (bRoutineReloadPolicy)
                    KeepOrdinaryAction(Candidate, Index, CandidateScore,
                        OrdinaryAction, OrdinaryTarget, OrdinaryScore);
                if (CandidateScore > Score)
                {
                    Action = Candidate;
                    TargetIndex = Index;
                    Score = CandidateScore;
                    bFound = CandidateScore > -1000.0;
                    iConditionalPaidReload = 0;
                }
            }
        }
        else if (IsSupportedRevival(AbilityTemplate, RevivalPoints, RevivalCharges))
        {
            if (TargetReview != none && Candidate.AvailableTargets.Length == 0)
                TargetReview.NoteRevival(Ability.ObjectID, INDEX_NONE, 0, "no_targets", -10000.0);
            for (Index = 0; Index < Candidate.AvailableTargets.Length && Index < 32; ++Index)
            {
                CandidateScore = ScoreRevivalTarget(History, UnitState, Ability,
                    Candidate.AvailableTargets[Index], RevivalPoints, RevivalCharges,
                    RevivalGate, RevivalPatientID, RevivalDetail);
                if (TargetReview != none)
                    TargetReview.NoteRevival(Ability.ObjectID, Index, RevivalPatientID, RevivalGate, CandidateScore, RevivalDetail);
                if (bRoutineReloadPolicy)
                    KeepOrdinaryAction(Candidate, Index, CandidateScore,
                        OrdinaryAction, OrdinaryTarget, OrdinaryScore);
                if (CandidateScore > Score && CandidateScore > -1000.0)
                {
                    Action = Candidate;
                    TargetIndex = Index;
                    Score = CandidateScore;
                    bFound = true;
                    iConditionalPaidReload = 0;
                }
            }
        }
        else if (IsSupportedStasis(AbilityTemplate))
        {
            // Use the unmodified native action/target, not a synthetic dispatch.
            for (Index = 0; Index < Candidate.AvailableTargets.Length && Index < 32; ++Index)
            {
                TargetUnit = XComGameState_Unit(History.GetGameStateForObjectID(
                    Candidate.AvailableTargets[Index].PrimaryTarget.ObjectID));
                CandidateScore = ScoreStasisTarget(UnitState, Ability,
                    Candidate.AvailableTargets[Index], TargetUnit, VisibleEnemies, StasisTargetGate,
                    StasisSquad, StasisDetail);
                if (StasisEvidence == "" || CandidateScore > BestStasisEvidenceScore)
                {
                    BestStasisEvidenceScore = CandidateScore;
                    ControlTargetID = Candidate.AvailableTargets[Index].PrimaryTarget.ObjectID;
                    StasisEvidence = "ability_id=" $ Ability.ObjectID
                        @ "target=" $ ControlTargetID @ "gate=" $ StasisTargetGate @ "score=" $ CandidateScore
                        @ StasisDetail;
                }
                if (CandidateScore > -1000.0 && bRoutineReloadPolicy)
                    KeepOrdinaryAction(Candidate, Index, CandidateScore,
                        OrdinaryAction, OrdinaryTarget, OrdinaryScore);
                if (CandidateScore > Score && CandidateScore > -1000.0)
                {
                    Action = Candidate;
                    TargetIndex = Index;
                    Score = CandidateScore;
                    bFound = true;
                    iConditionalPaidReload = 0;
                }
            }
        }
        else
        {
            SelfIndex = FindSelfTarget(Candidate, UnitState.ObjectID);
            if (Candidate.AvailableTargets.Length > 0 && SelfIndex == INDEX_NONE)
            {
                if (HunkerRecorder != none && (default.ReloadAbilities.Find(AbilityName) != INDEX_NONE
                    || default.HunkerAbilities.Find(AbilityName) != INDEX_NONE))
                    HunkerRecorder.RecordCombatCheck(UnitState, Ability, ContactHistoryIndex, INDEX_NONE, "self_target");
                continue;
            }
            if (default.HunkerAbilities.Find(AbilityName) != INDEX_NONE
                && (UnitCache.UnitObjectRef.ObjectID != UnitState.ObjectID
                    || UnitCache.LastUpdateHistoryIndex != ContactHistoryIndex))
            {
                if (HunkerRecorder != none)
                    HunkerRecorder.RecordCombatCheck(UnitState, Ability, ContactHistoryIndex, SelfIndex, "stale_hunker_cache");
                continue;
            }
            CandidateScore = ScoreSelfAction(UnitState, Ability, AbilityName, VisibleEnemies,
                bSquadOverwatchSafe, bRecentContact, bRoutineReloadPolicy, iConditionalCandidate,
                ContactHistoryIndex, HunkerRecorder);
            if (AbilityName == 'Reload' && CandidateScore > 0.0 && CandidateScore <= 3.0
                && VisibleEnemies.Length > 0 && CivilianMargin < 0
                && CanStageReload(UnitState, Ability, UnitCache, VisibleEnemies))
                CandidateScore = 44.0;
            if (HunkerRecorder != none && (default.ReloadAbilities.Find(AbilityName) != INDEX_NONE
                || default.HunkerAbilities.Find(AbilityName) != INDEX_NONE || default.OverwatchAbilities.Find(AbilityName) != INDEX_NONE))
                HunkerRecorder.RecordCombatCheck(UnitState, Ability, ContactHistoryIndex, SelfIndex, "self_value", CandidateScore);
            if (CivilianDelay != none && CivilianMargin >= 0 && iConditionalCandidate == 0
                && (AbilityName == 'Reload' || default.OverwatchAbilities.Find(AbilityName) != INDEX_NONE))
                CivilianDelay.NoteWait(UnitState, Ability, Candidate, SelfIndex, CandidateScore, AbilityName == 'Reload');
            if (PairOpening != none && AbilityName == 'HunkerDown' && CandidateScore > 0.0)
                PairOpening.NoteHunker(UnitState, Ability.ObjectID, CandidateScore);
            if (bRoutineReloadPolicy)
            {
                if (iConditionalCandidate > 0)
                    KeepOrdinaryAction(Candidate, SelfIndex, ScorePartialReload(false, false),
                        OrdinaryAction, OrdinaryTarget, OrdinaryScore);
                else
                    KeepOrdinaryAction(Candidate, SelfIndex, CandidateScore,
                        OrdinaryAction, OrdinaryTarget, OrdinaryScore);
            }
            if (CandidateScore > Score)
            {
                Action = Candidate;
                TargetIndex = SelfIndex;
                Score = CandidateScore;
                bFound = CandidateScore > -1000.0;
                iConditionalPaidReload = iConditionalCandidate;
            }
        }
    }
    if (bFound && CivilianDelay != none && CivilianMargin >= 0 && !bRoutineReloadPolicy
        && CivilianDelay.PreferReload(UnitState, Action, TargetIndex, Score))
    {
        Action = CivilianDelay.Retained;
        TargetIndex = CivilianDelay.RetainedSlot;
        Score = CivilianDelay.RetainedValue;
    }
    if (StasisEvidence != "")
        StasisEvidence = StasisEvidence @ DescribeStasisComparison(ControlTargetID, BestStasisEvidenceScore,
            DirectTargetID, BestDirectScore, DirectKillChance);
    if (StandingShots != none)
        StandingShots.EndScan(Action, TargetIndex);
    if (AidReview != none)
        AidReview.EndScan(bFound, Action.AbilityObjectRef.ObjectID, TargetIndex, Score);
    return bFound;
}

/** Price an already legal current rifle shot after spending preparation AP.
 * Reuse the same aim, effects, regeneration, Bind and focus paths as the direct
 * candidate. This private reader must not overwrite the offer recorded for a
 * different target. No civilian deadlines, movement or additional targets.
 */
static function float RetainedStandardPrice(XComGameState_Unit Soldier, XComGameState_Ability WeaponAction,
    const out AvailableTarget Target, XComGameState_Unit Enemy, const out GameRulesCache_Unit Cache, int FocusID,
    out APX_ShotOffers Prices)
{
    local float Value, Kill;
    local int MissRelease;

    if (Cache.UnitObjectRef.ObjectID != Soldier.ObjectID
        || Cache.LastUpdateHistoryIndex != `XCOMHISTORY.GetCurrentHistoryIndex()
        || Target.PrimaryTarget.ObjectID != Enemy.ObjectID || WeaponAction.bRemoved)
        return 0.0;
    // Reuse the current weapon's bound source while scanning its targets.
    if (Prices == none)
    {
        Prices = new class'APX_ShotOffers';
        Prices.BeginStandard(Soldier, WeaponAction, Cache, Cache.LastUpdateHistoryIndex, -1);
    }
    Value = ScoreAttack(WeaponAction, Target, Enemy, true, -1, false, false, Kill, MissRelease, none, Prices);
    if (FocusID > 0 && Enemy.ObjectID == FocusID && Value > 5.0
        && class'APX_RevealedFocus'.static.Qualifies(Soldier, Enemy, Kill))
        Value += class'APX_RevealedFocus'.static.LegalShotFocusBonus(true, true, true, true,
            Enemy.GetCurrentStat(eStat_HP) / FMax(1.0, Enemy.GetMaxStat(eStat_HP)));
    return Value;
}

/** Format one failed check. Only bounded field names, numbers, class names and
 * presence flags are recorded. Do not evaluate delegates or stringify objects.
 */
private static function string RevivalMismatch(string FieldName, string Observed)
{
    Observed = Repl(Repl(Repl(Observed, "|", "/"), Chr(13), " "), Chr(10), " ");
    return "|revival_field=" $ FieldName $ "|revival_observed=" $ Observed;
}

/** Name the installed class without dereferencing an absent trigger, style or effect. */
private static function string RevivalClassName(Object Instance)
{
    if (Instance == none)
        return "absent";
    return string(Instance.Class.Name);
}

/** Check the ordered structural requirements before indexing triggers or effects.
 * Empty means this stage passed. Common exclusions use only literals and the stock enum.
 */
private static function string RevivalInputMismatch(X2AbilityTemplate Template)
{
    if (Template == none)
        return RevivalMismatch("Template", "absent");
    if (Template.bIsPassive)
        return "|revival_field=bIsPassive|revival_observed=1";
    if (Template.Hostility != eHostility_Defensive)
        return "|revival_field=Hostility|revival_observed=" $ string(Template.Hostility);
    if (Template.AbilityMultiTargetStyle != none)
        return RevivalMismatch("AbilityMultiTargetStyle", RevivalClassName(Template.AbilityMultiTargetStyle));
    if (Template.AbilityMultiTargetEffects.Length != 0)
        return RevivalMismatch("AbilityMultiTargetEffects.Length", string(Template.AbilityMultiTargetEffects.Length));
    if (Template.AbilityShooterEffects.Length != 0)
        return RevivalMismatch("AbilityShooterEffects.Length", string(Template.AbilityShooterEffects.Length));
    if (Template.AbilityTargetEffects.Length != 2)
        return RevivalMismatch("AbilityTargetEffects.Length", string(Template.AbilityTargetEffects.Length));
    if (Template.SecondaryTargetingMethod != none)
        return RevivalMismatch("SecondaryTargetingMethod", string(Template.SecondaryTargetingMethod.Name));
    if (Template.TargetingMethod != none && Template.TargetingMethod.default.ProvidesPath)
        return RevivalMismatch("TargetingMethod.ProvidesPath", "1");
    if (Template.bAllowAmmoEffects)
        return RevivalMismatch("bAllowAmmoEffects", "1");
    if (Template.bAllowBonusWeaponEffects)
        return RevivalMismatch("bAllowBonusWeaponEffects", "1");
    if (Template.bUseThrownGrenadeEffects)
        return RevivalMismatch("bUseThrownGrenadeEffects", "1");
    if (Template.bUseLaunchedGrenadeEffects)
        return RevivalMismatch("bUseLaunchedGrenadeEffects", "1");
    if (Template.AbilityTriggers.Length != 1)
        return RevivalMismatch("AbilityTriggers.Length", string(Template.AbilityTriggers.Length));
    if (Template.AbilityTriggers[0] == none || Template.AbilityTriggers[0].Class != class'X2AbilityTrigger_PlayerInput')
        return RevivalMismatch("AbilityTriggers[0]", RevivalClassName(Template.AbilityTriggers[0]));
    if (Template.AbilityToHitCalc == none || Template.AbilityToHitCalc.Class != class'X2AbilityToHitCalc_DeadEye')
        return RevivalMismatch("AbilityToHitCalc", RevivalClassName(Template.AbilityToHitCalc));
    return "";
}

/** Verify the single target style and the first, cleansing effect. The AP effect
 * is checked separately before validating the cleanse class and delegate.
 */
private static function string RevivalCleanseMismatch(X2AbilityTemplate Template)
{
    local X2AbilityTarget_Single SingleTarget;
    local X2Effect_RemoveEffects Removal;

    SingleTarget = X2AbilityTarget_Single(Template.AbilityTargetStyle);
    if (SingleTarget == none || SingleTarget.Class != class'X2AbilityTarget_Single')
        return RevivalMismatch("AbilityTargetStyle", RevivalClassName(Template.AbilityTargetStyle));
    if (SingleTarget.bAllowInteractiveObjects)
        return RevivalMismatch("Target.bAllowInteractiveObjects", "1");
    if (SingleTarget.bAllowDestructibleObjects)
        return RevivalMismatch("Target.bAllowDestructibleObjects", "1");

    Removal = X2Effect_RemoveEffects(Template.AbilityTargetEffects[0]);
    if (Removal == none)
        return RevivalMismatch("AbilityTargetEffects[0]", RevivalClassName(Template.AbilityTargetEffects[0]));
    if (Removal.bCheckSource)
        return RevivalMismatch("Removal.bCheckSource", "1");
    if (!Removal.bCleanse)
        return RevivalMismatch("Removal.bCleanse", "0");
    if (!Removal.bApplyOnHit)
        return RevivalMismatch("Removal.bApplyOnHit", "0");
    if (Removal.bAppliesDamage)
        return RevivalMismatch("Removal.bAppliesDamage", "1");
    if (Removal.TargetConditions.Length != 0)
        return RevivalMismatch("Removal.TargetConditions.Length", string(Removal.TargetConditions.Length));
    if (Removal.DamageTypes.Length != 0)
        return RevivalMismatch("Removal.DamageTypes.Length", string(Removal.DamageTypes.Length));
    if (Removal.ApplyChance != 0)
        return RevivalMismatch("Removal.ApplyChance", string(Removal.ApplyChance));
    if (Removal.MinStatContestResult != 0)
        return RevivalMismatch("Removal.MinStatContestResult", string(Removal.MinStatContestResult));
    if (Removal.MaxStatContestResult != 0)
        return RevivalMismatch("Removal.MaxStatContestResult", string(Removal.MaxStatContestResult));
    if (Removal.EffectNamesToRemove.Find(class'X2StatusEffects'.default.UnconsciousName) == INDEX_NONE)
        return RevivalMismatch("Removal.UnconsciousName", "absent");
    return "";
}

/**
 * Verify the inherited relevance check against a second declaration, not
 * only the mutable stock default. An explicitly CDO-bound function cannot
 * see this patient's configured removal list.
 */
private static function bool DeclaredCleanse(X2Effect_RemoveEffectsByDamageType Removal)
{
    local X2Effect_RemoveEffectsByDamageType Reference;
    local delegate<X2Effect.ApplyChanceCheck> Declared, DefaultMethod;

    Declared = class'APX_CleanseBinding'.default.DeclaredCheck;
    if (Removal == none || Declared == none || Removal.ApplyChanceFn != Declared)
        return false;
    Reference = X2Effect_RemoveEffectsByDamageType(class'XComEngine'.static.GetClassDefaultObject(
        class'X2Effect_RemoveEffectsByDamageType'));
    if (Reference == none || Reference.Class != class'X2Effect_RemoveEffectsByDamageType')
        return false;
    DefaultMethod = Reference.DamageTypesRelevant;
    return DefaultMethod != none && DefaultMethod != Declared && Reference.ApplyChanceFn == Declared;
}

/** Require plain AP restoration and then verify the original cleanse callback by
 * identity only. Reuse the Stasis application check without emitting Stasis keys.
 */
private static function string RevivalRestoreMismatch(X2AbilityTemplate Template)
{
    local X2Effect_RestoreActionPoints Restore;
    local X2Effect_RemoveEffects Removal;
    local X2Effect_RemoveEffectsByDamageType TypedRemoval;
    local delegate<X2Effect.ApplyChanceCheck> StandardRelevance;
    local string Detail;

    Restore = X2Effect_RestoreActionPoints(Template.AbilityTargetEffects[1]);
    if (Restore == none || Restore.Class != class'X2Effect_RestoreActionPoints')
        return RevivalMismatch("AbilityTargetEffects[1]", RevivalClassName(Template.AbilityTargetEffects[1]));
    Detail = StasisApplicationMismatch(Restore);
    if (Detail != "")
    {
        Detail = Repl(Detail, "|stasis_cleanup_field=", "|revival_field=Restore.");
        return Repl(Detail, "|stasis_cleanup_", "|revival_");
    }
    if (Restore.DamageTypes.Length != 0)
        return RevivalMismatch("Restore.DamageTypes.Length", string(Restore.DamageTypes.Length));

    Removal = X2Effect_RemoveEffects(Template.AbilityTargetEffects[0]);
    TypedRemoval = X2Effect_RemoveEffectsByDamageType(Removal);
    if (TypedRemoval != none && TypedRemoval.Class == class'X2Effect_RemoveEffectsByDamageType')
        StandardRelevance = TypedRemoval.DamageTypesRelevant;
    else if (Removal.Class != class'X2Effect_RemoveEffects')
        return RevivalMismatch("Removal.Class", RevivalClassName(Removal));
    if (Removal.ApplyChanceFn != none && Removal.ApplyChanceFn != StandardRelevance
        && (StandardRelevance == none || !DeclaredCleanse(TypedRemoval)))
        return RevivalMismatch("Removal.ApplyChanceFn", "unexpected");
    return "";
}

/** Read declared AP and charge costs in either order. Empty means both are
 * positive and all restrictions passed. Native affordability is independent.
 */
private static function string ReadRevivalCosts(X2AbilityTemplate Template,
    out int PointCost, out int ChargeCost)
{
    local X2AbilityCost Cost, UnknownCost;
    local X2AbilityCost_ActionPoints Points;
    local X2AbilityCost_Charges Charges;

    PointCost = 0;
    ChargeCost = 0;
    if (Template.AbilityCosts.Length != 2)
        return RevivalMismatch("AbilityCosts.Length", string(Template.AbilityCosts.Length));
    foreach Template.AbilityCosts(Cost)
    {
        if (Cost == none)
            return RevivalMismatch("Cost", "absent");
        if (Cost.bFreeCost)
            return RevivalMismatch("Cost.bFreeCost", "1");
        if (Cost.Class == class'X2AbilityCost_ActionPoints')
        {
            Points = X2AbilityCost_ActionPoints(Cost);
            if (Points.bMoveCost)
                return RevivalMismatch("Points.bMoveCost", "1");
            if (Points.bConsumeAllPoints)
                return RevivalMismatch("Points.bConsumeAllPoints", "1");
            if (Points.bAddWeaponTypicalCost)
                return RevivalMismatch("Points.bAddWeaponTypicalCost", "1");
            if (Points.AllowedTypes.Length == 0)
                return RevivalMismatch("Points.AllowedTypes.Length", "0");
            PointCost = Points.iNumPoints;
        }
        else if (Cost.Class == class'X2AbilityCost_Charges')
        {
            Charges = X2AbilityCost_Charges(Cost);
            if (Charges.SharedAbilityCharges.Length != 0)
                return RevivalMismatch("Charges.SharedAbilityCharges.Length", string(Charges.SharedAbilityCharges.Length));
            if (Charges.bAlsoExpendChargesOnSharedBondmateAbility)
                return RevivalMismatch("Charges.bAlsoExpendChargesOnSharedBondmateAbility", "1");
            ChargeCost = Charges.NumCharges;
        }
        else if (UnknownCost == none)
            UnknownCost = Cost;
    }
    // As before, only test for missing or nonpositive costs after checking
    // both entries. Do not report a synthetic zero as a declared amount.
    if (UnknownCost != none)
        return RevivalMismatch("AbilityCosts.Class", RevivalClassName(UnknownCost));
    if (Points == none)
        return RevivalMismatch("AbilityCosts.ActionPoints", "absent");
    if (PointCost <= 0)
        return RevivalMismatch("Points.iNumPoints", string(PointCost));
    if (Charges == none)
        return RevivalMismatch("AbilityCosts.Charges", "absent");
    if (ChargeCost <= 0)
        return RevivalMismatch("Charges.NumCharges", string(ChargeCost));
    return "";
}

/** Run the same ordered gates for planning and availability reporting.
 * The two spend outputs are usable only on success (empty mismatch).
 */
private static function string RevivalTemplateMismatch(X2AbilityTemplate Template,
    out int PointCost, out int ChargeCost)
{
    local string Detail;

    Detail = RevivalInputMismatch(Template);
    if (Detail == "")
        Detail = RevivalCleanseMismatch(Template);
    if (Detail == "")
        Detail = RevivalRestoreMismatch(Template);
    if (Detail != "")
        return Detail;
    return ReadRevivalCosts(Template, PointCost, ChargeCost);
}

/** Match a player-input cleanse followed by standard AP restoration, regardless of name. */
static function bool IsSupportedRevival(X2AbilityTemplate Template,
    optional out int PointCost, optional out int ChargeCost)
{
    return RevivalTemplateMismatch(Template, PointCost, ChargeCost) == "";
}

/** Match the exact cache owner used for mechanism-based combat classification. */
private static function bool HasCombatOwner(XComGameState_Unit UnitState, XComGameState_Ability Ability)
{
    return UnitState != none && Ability != none && Ability.OwnerStateObject.ObjectID == UnitState.ObjectID;
}

/** Keep the named stock entry visible even when malformed. Also diagnose
 * renamed cleanse/restore pairs. This hint never authorizes an action.
 */
private static function bool IsRevivalObservation(XComGameState_Ability Ability, X2AbilityTemplate Template)
{
    if (Ability.GetMyTemplateName() == 'RevivalProtocol')
        return true;
    return Template != none && Template.AbilityTargetEffects.Length == 2
        && X2Effect_RemoveEffects(Template.AbilityTargetEffects[0]) != none
        && X2Effect_RestoreActionPoints(Template.AbilityTargetEffects[1]) != none;
}

/** Describe one read-only comparison with a reference on an available
 * class default object. Two empty delegates can never establish a match.
 */
static function string BindingComparison(bool bHasReference, bool bSameBinding)
{
    if (!bHasReference)
        return "missing";
    if (bSameBinding)
        return "match";
    return "mismatch";
}

/** Compare a nonempty instance mismatch against the named method and the
 * stored delegate separately. A modified default field need not be stock.
 */
private static function string RevivalDefaultEvidence(X2Effect_RemoveEffectsByDamageType Removal)
{
    local X2Effect_RemoveEffectsByDamageType Reference;
    local delegate<X2Effect.ApplyChanceCheck> MethodBinding, FieldBinding;

    Reference = X2Effect_RemoveEffectsByDamageType(class'XComEngine'.static.GetClassDefaultObject(
        class'X2Effect_RemoveEffectsByDamageType'));
    if (Reference == none || Reference.Class != class'X2Effect_RemoveEffectsByDamageType')
        return "|revival_cdo=unknown|revival_default=unknown";
    MethodBinding = Reference.DamageTypesRelevant;
    FieldBinding = Reference.ApplyChanceFn;
    return "|revival_cdo=" $ BindingComparison(MethodBinding != none, Removal.ApplyChanceFn == MethodBinding)
        $ "|revival_default=" $ BindingComparison(FieldBinding != none, Removal.ApplyChanceFn == FieldBinding);
}

/** Inspect only the typed cleanse in the owned offer. Unavailable inputs
 * have no reliable instance comparison. Never call the effect or authorize it.
 */
private static function string RevivalBindingEvidence(X2AbilityTemplate Template)
{
    local X2Effect_RemoveEffectsByDamageType Removal;
    local delegate<X2Effect.ApplyChanceCheck> InstanceBinding;

    if (Template.AbilityTargetEffects.Length != 2)
        return "|revival_fn=unknown";
    Removal = X2Effect_RemoveEffectsByDamageType(Template.AbilityTargetEffects[0]);
    if (Removal == none || Removal.Class != class'X2Effect_RemoveEffectsByDamageType')
        return "|revival_fn=unknown";
    if (Removal.ApplyChanceFn == none)
        return "|revival_fn=missing";
    InstanceBinding = Removal.DamageTypesRelevant;
    if (InstanceBinding == none)
        return "|revival_fn=unknown";
    if (Removal.ApplyChanceFn == InstanceBinding)
        return "|revival_fn=match";
    return "|revival_fn=mismatch" $ RevivalDefaultEvidence(Removal);
}

/** Append evidence only for a relevant friendly offer. Missing or foreign
 * ownership precludes template evaluation. No patient or hidden resources read.
 */
static function string DescribeRevivalAvailability(XComGameState_Unit UnitState, XComGameState_Ability Ability)
{
    local X2AbilityTemplate Template;
    local int PointCost, ChargeCost;
    local string Detail, Gate;

    if (Ability == none)
        return "";
    Template = Ability.GetMyTemplate();
    if (!IsRevivalObservation(Ability, Template))
        return "";
    if (!HasCombatOwner(UnitState, Ability))
    {
        Gate = "ability_owner";
        Detail = RevivalMismatch("OwnerStateObject.ObjectID", string(Ability.OwnerStateObject.ObjectID));
    }
    else if (Template == none)
    {
        Gate = "missing_template";
        Detail = RevivalMismatch("Template", "absent");
    }
    else
    {
        Detail = RevivalTemplateMismatch(Template, PointCost, ChargeCost);
        Gate = "recognized";
        if (Detail != "")
            Gate = "mismatch";
        Detail = Detail $ RevivalBindingEvidence(Template);
    }
    return "|revival_ability_id=" $ Ability.ObjectID $ "|revival_template_gate=" $ Gate $ Detail;
}

/** Preserve the original recovery value for a disabled patient. A unit that
 * can already act gains only the missing AP and the estimated stat relief.
 * Units are ranking points, not a probability of another shot.
 */
static function float ScoreRevivalUtility(float HealthFraction, int StandardPoints,
    int PointCost, int ChargeCost, optional bool bAlreadyActing, optional float StatRelief)
{
    local float Health, Value;

    if (HealthFraction <= 0.0 || StandardPoints < 0 || PointCost <= 0 || ChargeCost <= 0)
        return -10000.0;
    if (StandardPoints == 0 && !bAlreadyActing)
        return -10000.0;
    Health = FClamp(HealthFraction, 0.0, 1.0);
    Value = FMin(3.0, float(StandardPoints)) * 20.0;
    if (!bAlreadyActing)
        Value += 32.0 + Health * 16.0;
    Value += FClamp(StatRelief, 0.0, 24.0) * (0.5 + 0.5 * Health);
    Value -= PointCost * 8.0 + ChargeCost * 6.0;
    if (Value <= 0.0)
        return -10000.0;
    return Value;
}

/** Check the native impairment flags and persistent exclusions on an owned
 * patient. Dazed can itself set stun counters. An independent stun still vetoes.
 */
private static function string RevivalPatientGate(XComGameState_Unit Patient)
{
    if (!Patient.IsAlive())
        return "dead";
    if (Patient.IsBleedingOut())
        return "bleeding_out";
    if (Patient.IsBeingCarried())
        return "carried";
    if (Patient.GetMyTemplate() == none || !Patient.GetMyTemplate().bCanBeRevived)
        return "not_revivable";
    if (Patient.IsMindControlled() || Patient.IsInStasis() || Patient.IsFrozen()
        || Patient.IsInVoidConduit() || (Patient.IsStunned() && !Patient.IsDazed())
        || (Patient.IsIncapacitated() && !Patient.IsUnconscious() && !Patient.IsPanicked() && !Patient.IsDazed())
        || Patient.IsUnitAffectedByEffectName(class'X2AbilityTemplateManager'.default.StunnedName)
        || Patient.IsUnitAffectedByEffectName(class'X2AbilityTemplateManager'.default.BoundName))
        return "other_incapacitation";
    if (!Patient.IsUnconscious() && !Patient.IsPanicked() && !Patient.IsDazed() && !Patient.IsDisoriented())
        return "no_revival_state";
    return "";
}

/** Match the two supported stock removal rules without executing the
 * template's delegate or calling ShouldRemoveEffect on a live instance.
 */
private static function bool RevivalRemovesEffect(X2Effect_RemoveEffects Removal, X2Effect_Persistent Status)
{
    local X2Effect_RemoveEffectsByDamageType TypedRemoval;
    local name DamageType;

    if (Removal.EffectNamesToRemove.Find(Status.EffectName) != INDEX_NONE)
        return true;
    TypedRemoval = X2Effect_RemoveEffectsByDamageType(Removal);
    if (TypedRemoval == none)
        return false;
    foreach Status.DamageTypes(DamageType)
    {
        if (TypedRemoval.DamageTypesToRemove.Find(DamageType) != INDEX_NONE)
            return true;
    }
    return false;
}

/** Read the applied additive changes on this patient, not the initial config.
 * Net positive or unknown modifiers never count as a penalty being lifted.
 */
private static function float RevivalStatRelief(XComGameState_Effect EffectState)
{
    local int Index;
    local float AimDelta, MobilityDelta;

    AimDelta = 0.0;
    MobilityDelta = 0.0;
    for (Index = 0; Index < EffectState.StatChanges.Length; ++Index)
    {
        if (EffectState.StatChanges[Index].ModOp != MODOP_Addition)
            continue;
        if (EffectState.StatChanges[Index].StatType == eStat_Offense)
            AimDelta += EffectState.StatChanges[Index].StatAmount;
        if (EffectState.StatChanges[Index].StatType == eStat_Mobility)
            MobilityDelta += EffectState.StatChanges[Index].StatAmount;
    }
    return FMax(0.0, -AimDelta) * 0.6 + FMax(0.0, -MobilityDelta) * 1.5;
}

/** A stock blind effect signals impairment but only scales sight range.
 * The caller already resolved this active effect on the patient. Require its
 * applied modifier and a plain template. Do not award sight recovery or AP.
 */
private static function bool IsRevivalSightPenalty(X2Effect_Persistent Status, XComGameState_Effect EffectState)
{
    return Status.Class == class'X2Effect_Blind' && Status.EffectAddedFn == none
        && Status.EffectRemovedFn == none && Status.EffectTickedFn == none && Status.ApplyOnTick.Length == 0
        && EffectState.StatChanges.Length == 1
        && EffectState.StatChanges[0].StatType == eStat_SightRadius
        && EffectState.StatChanges[0].ModOp == MODOP_PostMultiplication
        && EffectState.StatChanges[0].StatAmount > 0.0 && EffectState.StatChanges[0].StatAmount < 1.0;
}

/** Require a matching live effect for each of the four observed states.
 * A second, uncleansed blocker makes an AP recovery estimate unsafe.
 * Panic subclasses share one flag and one recovery. Other ailments alone
 * cannot qualify a target, even when the cleanse also covers their type.
 */
private static function string ReadRevivalEffects(XComGameStateHistory History, int HistoryIndex,
    XComGameState_Unit Patient, X2Effect_RemoveEffects Removal, out RevivalRecovery Recovery)
{
    local StateObjectReference EffectRef;
    local XComGameState_Effect EffectState;
    local X2Effect_Persistent Status;

    if (Removal == none || Patient.AffectedByEffects.Length > 128
        || Patient.AffectedByEffects.Length != Patient.AffectedByEffectNames.Length)
        return "incomplete_effects";
    foreach Patient.AffectedByEffects(EffectRef)
    {
        EffectState = XComGameState_Effect(History.GetGameStateForObjectID(
            EffectRef.ObjectID, eReturnType_Reference, HistoryIndex));
        if (EffectState == none || EffectState.bRemoved || EffectRef.ObjectID <= 0
            || EffectState.ObjectID != EffectRef.ObjectID
            || EffectState.ApplyEffectParameters.TargetStateObjectRef.ObjectID != Patient.ObjectID)
            return "invalid_effect";
        Status = EffectState.GetX2Effect();
        if (Status == none)
            return "invalid_effect";

        if (Status.EffectName == class'X2StatusEffects'.default.UnconsciousName)
            Recovery.bUnconscious = true;
        else if (Status.IsA('X2Effect_Panicked'))
            Recovery.bPanicked = true;
        else if (Status.EffectName == class'X2AbilityTemplateManager'.default.DazedName
            && Status.Class == class'X2Effect_Dazed')
            Recovery.bDazed = true;
        else if (Status.EffectName == class'X2AbilityTemplateManager'.default.DisorientedName)
            Recovery.bDisoriented = true;
        else
        {
            if (Status.IsA('X2Effect_Stunned')
                || (Status.bIsImpairing && !IsRevivalSightPenalty(Status, EffectState)))
                return "other_incapacitation";
            continue;
        }
        if (!RevivalRemovesEffect(Removal, Status))
            return "effect_not_removed";
        if (Status.IsA('X2Effect_PersistentStatChange'))
            Recovery.StatRelief = FMax(Recovery.StatRelief, RevivalStatRelief(EffectState));
    }
    if (Recovery.bUnconscious != Patient.IsUnconscious() || Recovery.bPanicked != Patient.IsPanicked()
        || Recovery.bDazed != Patient.IsDazed() || Recovery.bDisoriented != Patient.IsDisoriented())
        return "effect_state_mismatch";
    return "";
}

/** Simulate the order of the two effects with scalars only. Standard points
 * already held by a blocked unit become usable once. Daze can return a point
 * before the top-up. Never consume, grant or inspect reserve/special points.
 */
private static function EstimateRevivalPoints(XComGameState_Unit Patient, int TurnPoints,
    out RevivalRecovery Recovery)
{
    Recovery.BeforeAP = Patient.NumActionPoints(class'X2CharacterTemplateManager'.default.StandardActionPoint);
    if (Recovery.bUnconscious || Recovery.bPanicked || Recovery.bDazed)
        Recovery.UnlockedAP = Recovery.BeforeAP;
    if (Recovery.bDazed && Patient.StunnedThisTurn > 0)
        Recovery.DazeAP = 1;
    Recovery.RefillAP = Max(0, TurnPoints - Recovery.BeforeAP - Recovery.DazeAP);
    Recovery.UsableAP = Recovery.UnlockedAP + Recovery.DazeAP + Recovery.RefillAP;
}

/** Short evidence for the existing per-slot marker. Includes one shared AP
 * total across all cleared conditions, even when multiple flags are set.
 */
private static function string DescribeRevivalRecovery(const out RevivalRecovery Recovery,
    float HealthFraction, int PointCost, int ChargeCost)
{
    return "unconscious=" $ Recovery.bUnconscious @ "panicked=" $ Recovery.bPanicked
        @ "dazed=" $ Recovery.bDazed @ "disoriented=" $ Recovery.bDisoriented
        @ "ap_before=" $ Recovery.BeforeAP @ "ap_unlocked=" $ Recovery.UnlockedAP
        @ "ap_dazed=" $ Recovery.DazeAP @ "ap_refill=" $ Recovery.RefillAP
        @ "usable_ap=" $ Recovery.UsableAP @ "stat_relief=" $ Recovery.StatRelief
        @ "hp_fraction=" $ HealthFraction @ "point_cost=" $ PointCost @ "charge_cost=" $ ChargeCost;
}

/** Label a failed native activation without spending resources or repeating
 * the availability check. Keep unknown native names out of marker fields.
 */
private static function string RevivalActivationGate(name ResultCode)
{
    if (ResultCode == 'AA_Success')
        return "";
    if (ResultCode == 'AA_CannotAfford_ActionPoints')
        return "insufficient_ap";
    if (ResultCode == 'AA_CannotAfford_Charges')
        return "insufficient_charges";
    return "activation_rejected";
}

/** Score one original native target of a confirmed revival ability. Return
 * -10000 on rejection. Gate describes the first failed check or qualification.
 * PatientID stays zero until the slot resolves to a locally controlled ally.
 * Evidence describes a completed estimate only. No simulated invocation,
 * mutation of AP or changes to the native slot.
 */
private static function float ScoreRevivalTarget(XComGameStateHistory History,
    XComGameState_Unit SourceUnit, XComGameState_Ability Ability, AvailableTarget Target,
    int PointCost, int ChargeCost, out string Gate, out int PatientID, out string Evidence)
{
    local XComGameState_Unit Patient;
    local int HistoryIndex;
    local float Utility, HealthFraction;
    local RevivalRecovery Recovery;
    local X2AbilityTemplate Template;

    Evidence = "";
    PatientID = 0;
    Gate = "invalid_offer";
    if (History == none || History != `XCOMHISTORY || SourceUnit == none || Ability == none
        || Ability.OwnerStateObject.ObjectID != SourceUnit.ObjectID || Ability.bRemoved
        || SourceUnit.GetTeam() != eTeam_XCom || Target.AdditionalTargets.Length != 0
        || Target.PrimaryTarget.ObjectID <= 0)
        return -10000.0;
    HistoryIndex = History.GetCurrentHistoryIndex();
    Gate = "stale_offer";
    if (History.GetGameStateForObjectID(SourceUnit.ObjectID, eReturnType_Reference, HistoryIndex) != SourceUnit
        || History.GetGameStateForObjectID(Ability.ObjectID, eReturnType_Reference, HistoryIndex) != Ability)
        return -10000.0;
    Gate = RevivalActivationGate(Ability.CanActivateAbility(SourceUnit));
    if (Gate != "")
        return -10000.0;

    Patient = XComGameState_Unit(History.GetGameStateForObjectID(
        Target.PrimaryTarget.ObjectID, eReturnType_Reference, HistoryIndex));
    Gate = "invalid_patient";
    if (Patient == none || Patient.ObjectID == SourceUnit.ObjectID
        || Patient.GetTeam() != eTeam_XCom || !SourceUnit.IsFriendlyUnit(Patient)
        || Patient.ControllingPlayer.ObjectID != SourceUnit.ControllingPlayer.ObjectID
        || Patient.GetAssociatedPlayerID() != SourceUnit.GetAssociatedPlayerID()
        || Patient.bRemoved || Patient.bRemovedFromPlay || Patient.IsCivilian()
        || Patient.GetMyTemplate() == none || Patient.GetMyTemplate().bIsCosmetic)
        return -10000.0;
    PatientID = Target.PrimaryTarget.ObjectID;
    Gate = RevivalPatientGate(Patient);
    if (Gate != "")
        return -10000.0;

    Template = Ability.GetMyTemplate();
    Gate = "target_rejected";
    if (Template == none || Template.AbilityTargetEffects.Length != 2
        || Template.CheckTargetConditions(Ability, SourceUnit, Patient) != 'AA_Success')
        return -10000.0;
    Gate = "history_changed";
    if (History.GetCurrentHistoryIndex() == HistoryIndex)
        Gate = ReadRevivalEffects(History, HistoryIndex, Patient,
            X2Effect_RemoveEffects(Template.AbilityTargetEffects[0]), Recovery);
    if (Gate == "")
    {
        EstimateRevivalPoints(Patient, class'X2CharacterTemplateManager'.default.StandardActionsPerTurn, Recovery);
        HealthFraction = Patient.GetCurrentStat(eStat_HP) / FMax(1.0, Patient.GetMaxStat(eStat_HP));
        Utility = ScoreRevivalUtility(HealthFraction, Recovery.UsableAP, PointCost, ChargeCost,
            !Recovery.bUnconscious && !Recovery.bPanicked && !Recovery.bDazed, Recovery.StatRelief);
    }
    if (History.GetCurrentHistoryIndex() != HistoryIndex)
    {
        Gate = "history_changed";
        PatientID = 0;
    }
    if (Gate != "")
        return -10000.0;
    Evidence = DescribeRevivalRecovery(Recovery, HealthFraction, PointCost, ChargeCost);
    Gate = "qualified";
    if (Utility <= -1000.0)
        Gate = "utility_rejected";
    return Utility;
}

/** Confirm deterministic stock-shaped effect application without invoking it.
 * Unknown chance callbacks, conditional effects and stat contests are unsupported.
 */
private static function bool IsPlainStasisEffect(X2Effect Effect)
{
    return StasisApplicationMismatch(Effect) == "";
}

/** Format one read-only mismatch as additional ability-record fields.
 * Booleans are 0/1, array values are counts, and delegates are present/absent
 * (never called). Escape record delimiters and line endings in native names.
 * An empty mismatch is reserved for a recognized effect.
 */
private static function string FormatStasisCleanupMismatch(string FieldName, string Expected, string Observed)
{
    Expected = Repl(Repl(Repl(Expected, "|", "/"), Chr(13), " "), Chr(10), " ");
    Observed = Repl(Repl(Repl(Observed, "|", "/"), Chr(13), " "), Chr(10), " ");
    return "|stasis_cleanup_field=" $ FieldName
        $ "|stasis_cleanup_expected=" $ Expected
        $ "|stasis_cleanup_observed=" $ Observed;
}

/** Preserve the shared plain-effect contract, but identify its first failed
 * field in the original order. This also backs IsPlainStasisEffect for Revival
 * and the persistent Stasis effect; those callers use only the empty/nonempty
 * result. No target, callback, chance roll or game-state operation is executed.
 */
private static function string StasisApplicationMismatch(X2Effect Effect)
{
    if (Effect == none)
        return FormatStasisCleanupMismatch("Effect", "present", "absent");
    if (!Effect.bApplyOnHit)
        return FormatStasisCleanupMismatch("bApplyOnHit", "1", "0");
    if (Effect.bApplyOnMiss)
        return FormatStasisCleanupMismatch("bApplyOnMiss", "0", "1");
    if (Effect.bAppliesDamage)
        return FormatStasisCleanupMismatch("bAppliesDamage", "0", "1");
    if (Effect.ApplyChance != 0)
        return FormatStasisCleanupMismatch("ApplyChance", "0", string(Effect.ApplyChance));
    if (Effect.ApplyChanceFn != none)
        return FormatStasisCleanupMismatch("ApplyChanceFn", "absent", "present");
    if (Effect.MinStatContestResult != 0)
        return FormatStasisCleanupMismatch("MinStatContestResult", "0", string(Effect.MinStatContestResult));
    if (Effect.MaxStatContestResult != 0)
        return FormatStasisCleanupMismatch("MaxStatContestResult", "0", string(Effect.MaxStatContestResult));
    if (Effect.TargetConditions.Length != 0)
        return FormatStasisCleanupMismatch("TargetConditions.Length", "0", string(Effect.TargetConditions.Length));
    return "";
}

/** Recognize the two verified native cleanup sets: the base Viper link or
 * the base link plus both Alien Hunters sustained-control links. DLC_2's
 * X2Helpers_DLC_Day60.OnPostAbilityTemplatesCreated adds both names. Match
 * effect identities, not the ability name; avoid a hard DLC class import.
 * X2Effect_RemoveEffects.ShouldRemoveEffect tests membership, so order is
 * irrelevant. Reject every other count, unknown name or duplicate. Return
 * the first failing field and observed value without invoking the effect.
 */
private static function string StasisCleanupNamesMismatch(const out array<name> Names)
{
    local name BindName, EffectName;
    local int Index;
    local string Detail, AllowedNames;

    BindName = class'X2Ability_Viper'.default.BindSustainedEffectName;
    if (Names.Length == 1)
    {
        if (Names[0] != BindName)
            return FormatStasisCleanupMismatch("EffectNamesToRemove[0]", string(BindName), string(Names[0]));
        return "";
    }
    if (Names.Length != 3)
        return FormatStasisCleanupMismatch("EffectNamesToRemove.Length", "1_or_3", string(Names.Length));
    AllowedNames = string(BindName) $ ",IcarusDropGrabbeeEffect_Sustained,KingBindSustainedEffect";
    for (Index = 0; Index < Names.Length; ++Index)
    {
        EffectName = Names[Index];
        Detail = "EffectNamesToRemove[" $ Index $ "]";
        if (EffectName != BindName && EffectName != 'IcarusDropGrabbeeEffect_Sustained'
            && EffectName != 'KingBindSustainedEffect')
            return FormatStasisCleanupMismatch(Detail, AllowedNames, string(EffectName));
        if (Names.Find(EffectName) != Index)
            return FormatStasisCleanupMismatch(Detail, "unique_name", string(EffectName));
    }
    return "";
}

/** Check the exact first native effect declared by Stasis, preserving the
 * previous application/cleanse predicate order. The verified native names
 * are checked separately; no ability-name shortcut or callback is used.
 */
private static function string StasisBindCleanupMismatch(X2Effect Cleanup)
{
    local X2Effect_RemoveEffects Removal;
    local string Detail;

    if (Cleanup == none)
        return FormatStasisCleanupMismatch("Class", string(class'X2Effect_RemoveEffects'), "absent");
    Removal = X2Effect_RemoveEffects(Cleanup);
    if (Removal == none || Removal.Class != class'X2Effect_RemoveEffects')
        return FormatStasisCleanupMismatch("Class", string(class'X2Effect_RemoveEffects'), string(Cleanup.Class));
    Detail = StasisApplicationMismatch(Removal);
    if (Detail != "")
        return Detail;
    if (Removal.bCheckSource)
        return FormatStasisCleanupMismatch("bCheckSource", "0", "1");
    if (!Removal.bCleanse)
        return FormatStasisCleanupMismatch("bCleanse", "1", "0");
    if (Removal.DamageTypes.Length != 0)
        return FormatStasisCleanupMismatch("DamageTypes.Length", "0", string(Removal.DamageTypes.Length));
    return StasisCleanupNamesMismatch(Removal.EffectNamesToRemove);
}

/** Recognize the one-AP Stasis mechanism by structure, independently of its ability name. */
static function bool IsSupportedStasis(X2AbilityTemplate Template)
{
    return StasisTemplateGate(Template) == "recognized";
}

/** Report the first recognition gate that fails on the actual installed ability template. */
static function string StasisTemplateGate(X2AbilityTemplate Template)
{
    local X2AbilityCost_ActionPoints Cost;
    local X2AbilityTarget_Single SingleTarget;
    local X2Condition_Visibility Visibility;

    if (Template == none)
        return "template_missing";
    if (Template.AbilityTargetEffects.Length != 2)
        return "target_effect_count";
    if (Template.AbilityMultiTargetStyle != none || Template.AbilityMultiTargetEffects.Length != 0
        || Template.AbilityShooterEffects.Length != 0 || Template.AbilityMultiTargetConditions.Length != 0
        || Template.AbilityEventListeners.Length != 0 || Template.PostActivationEvents.Length != 0
        || Template.bIsPassive || Template.SecondaryTargetingMethod != none
        || Template.bAllowAmmoEffects || Template.bAllowBonusWeaponEffects
        || Template.bUseThrownGrenadeEffects || Template.bUseLaunchedGrenadeEffects
        || Template.Hostility != eHostility_Offensive || Template.BuildNewGameStateFn == none)
        return "activation_shape";
    if (Template.AbilityCosts.Length != 1)
        return "cost_count";
    if (Template.AbilityTargetConditions.Length != 2)
        return "target_condition_count";
    if (Template.AbilityTriggers.Length != 1 || Template.AbilityTriggers[0] == none
        || Template.AbilityTriggers[0].Class != class'X2AbilityTrigger_PlayerInput')
        return "input_trigger";
    if (Template.AbilityToHitCalc == none || Template.AbilityToHitCalc.Class != class'X2AbilityToHitCalc_DeadEye')
        return "hit_calc";

    SingleTarget = X2AbilityTarget_Single(Template.AbilityTargetStyle);
    if (SingleTarget == none || SingleTarget.Class != class'X2AbilityTarget_Single'
        || SingleTarget.bAllowInteractiveObjects || SingleTarget.bAllowDestructibleObjects
        || (Template.TargetingMethod != none && Template.TargetingMethod.default.ProvidesPath))
        return "target_style";
    Cost = X2AbilityCost_ActionPoints(Template.AbilityCosts[0]);
    if (Cost == none || Cost.Class != class'X2AbilityCost_ActionPoints'
        || Cost.iNumPoints != 1 || Cost.bFreeCost || Cost.bConsumeAllPoints
        || Cost.bMoveCost || Cost.bAddWeaponTypicalCost || Cost.AllowedTypes.Length == 0)
        return "action_point_cost";

    if (Template.AbilityTargetConditions[0] == none
        || Template.AbilityTargetConditions[0].Class != class'X2Condition_StasisTarget')
        return "target_condition";
    Visibility = X2Condition_Visibility(Template.AbilityTargetConditions[1]);
    if (Visibility == none || Visibility.Class != class'X2Condition_Visibility'
        || !Visibility.bRequireGameplayVisible || !Visibility.bRequireBasicVisibility)
        return "visibility_condition";
    return StasisEffectGate(Template.AbilityTargetEffects[0], Template.AbilityTargetEffects[1]);
}

/** Verify the ordered cleanup and persistent effect, including duration and immunity behavior. */
private static function string StasisEffectGate(X2Effect Cleanup, X2Effect Control)
{
    local X2Effect_Stasis Stasis;

    if (StasisBindCleanupMismatch(Cleanup) != "")
        return "bind_cleanup";
    Stasis = X2Effect_Stasis(Control);
    if (Stasis == none || Stasis.Class != class'X2Effect_Stasis' || !IsPlainStasisEffect(Stasis))
        return "stasis_effect_application";
    if (Stasis.iNumTurns != 1 || Stasis.bInfiniteDuration
        || Stasis.WatchRule != eGameRule_PlayerTurnBegin || !Stasis.bUseSourcePlayerState
        || Stasis.bIgnorePlayerCheckOnTick || Stasis.bTickWhenApplied
        || Stasis.bCanTickEveryAction || Stasis.TickTriggers.Length != 0
        || Stasis.ApplyOnTick.Length != 0 || Stasis.iInitialShedChance != 0
        || Stasis.iPerTurnShedChance != 0 || Stasis.bUniqueTarget)
        return "stasis_effect_clock";
    if (Stasis.bRemoveWhenSourceDies || !Stasis.bRemoveWhenTargetDies
        || Stasis.bRemoveWhenSourceDamaged || Stasis.bRemoveWhenTargetConcealmentBroken
        || Stasis.EffectAddedFn != none || Stasis.EffectRemovedFn != none
        || Stasis.EffectTickedFn != none || Stasis.EffectAppliedEventName != ''
        || Stasis.GameStateEffectClass != class'XComGameState_Effect'
        || Stasis.DuplicateResponse != eDupe_Refresh || Stasis.bStackOnRefresh
        || Stasis.EffectName != class'X2Effect_Stasis'.default.EffectName)
        return "stasis_effect_lifecycle";
    return "recognized";
}

/** Identify relevant availability rows, including a named stock entry whose effect is missing.
 * The stock name is only a logging hint. The effect gate controls all actual recognition.
 */
static function string DescribeStasisAvailability(XComGameState_Unit UnitState, XComGameState_Ability Ability)
{
    local X2AbilityTemplate Template;
    local X2Effect Effect;
    local bool bRelated;
    local string Gate, CleanupDetail;

    if (Ability == none)
        return "";
    Template = Ability.GetMyTemplate();
    bRelated = Ability.GetMyTemplateName() == 'Stasis';
    if (!bRelated && Template != none)
    {
        foreach Template.AbilityTargetEffects(Effect)
        {
            if (X2Effect_Stasis(Effect) != none)
            {
                bRelated = true;
                break;
            }
        }
    }
    if (!bRelated)
        return "";
    Gate = "ability_owner";
    CleanupDetail = "";
    if (UnitState != none && Ability.OwnerStateObject.ObjectID == UnitState.ObjectID)
    {
        Gate = StasisTemplateGate(Template);
        // Only this gate guarantees the template has the ordered effect pair.
        // Re-read the same pure predicate; never inspect a foreign or missing effect.
        if (Gate == "bind_cleanup")
            CleanupDetail = StasisBindCleanupMismatch(Template.AbilityTargetEffects[0]);
    }
    return "|stasis_ability_id=" $ Ability.ObjectID $ "|stasis_template_gate=" $ Gate $ CleanupDetail;
}

/** Value at most one denied enemy turn in the existing action-score units.
 * Risk is the current-position exposure estimate, not predicted enemy AP.
 * Charge for the AP and for protecting the enemy from squad attacks until
 * the next source turn. A score of -10000 rejects this baseline estimate.
 * A separate, credible threat to a wounded soldier may still justify control.
 */
static function float ScoreStasisUtility(float Risk, float HealthFraction, int PointCost)
{
    local float Utility;

    if (Risk < 6.0 || HealthFraction <= 0.0 || PointCost != 1)
        return -10000.0;
    Utility = Risk * 3.0 - 8.0 - 6.0 * float(PointCost)
        - 8.0 * (1.0 - FClamp(HealthFraction, 0.0, 1.0));
    if (Utility <= 0.0)
        return -10000.0;
    return FMin(30.0, Utility);
}

/** Ordinary single-hit, stationary weapon fire. A template name alone does
 * not establish that the comparison or the cost of protecting a target applies.
 */
private static function bool IsStasisComparisonShot(X2AbilityTemplate Template)
{
    local X2AbilityToHitCalc_StandardAim Aim;

    if (Template == none || (Template.TargetingMethod != none && Template.TargetingMethod.default.ProvidesPath))
        return false;
    Aim = X2AbilityToHitCalc_StandardAim(Template.AbilityToHitCalc);
    return Aim != none && !Aim.bMeleeAttack && !Aim.bReactionFire && !Aim.bIndirectFire
        && !Aim.bMultiTargetOnly && BindSingleHitEffect(Template) != none;
}

/** Report the strongest direct shot from the completed native scan, even if a
 * different action won. The scores already include their respective costs.
 */
private static function string DescribeStasisComparison(int ControlID, float ControlScore,
    int ShotTargetID, float ShotScore, float KillChance)
{
    local string Outcome;

    if (ShotTargetID <= 0)
        return "comparison=no_supported_shot";
    Outcome = "shot_higher";
    if (ControlScore <= -1000.0)
        Outcome = "control_rejected";
    else if (ControlScore > ShotScore)
        Outcome = "control_higher";
    else if (ControlScore == ShotScore)
        Outcome = "tie";
    return "comparison=" $ Outcome @ "shot_target=" $ ShotTargetID @ "shot_score=" $ ShotScore
        @ "shot_kill_chance=" $ KillChance @ "same_target=" $ (ShotTargetID == ControlID);
}

/** Snapshot up to eight local soldiers once per ChooseAction. The ninth entry
 * signals an unsupported roster so iteration order cannot choose the sample.
 */
private static function ReadStasisSquad(out array<XComGameState_Unit> Soldiers)
{
    local XComGameState_Unit Ally;
    local int PlayerID;

    PlayerID = `TACTICALRULES.GetLocalClientPlayerObjectID();
    if (PlayerID <= 0)
        return;
    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Ally)
    {
        if (!class'APX_SquadPlanner'.static.IsLocalSoldier(Ally, PlayerID)
            || Ally.bRemoved || Ally.IsInStasis() || Ally.IsMindControlled())
            continue;
        Soldiers.AddItem(Ally);
        if (Soldiers.Length > 8)
            break;
    }
}

/** Estimate the fraction of this target's remaining durability a legal shot
 * could remove. Reuse the game's preview, never a future roll or a guaranteed hit.
 */
private static function float StasisFireShare(XComGameState_Ability Shot,
    AvailableTarget Target, XComGameState_Unit Enemy)
{
    local ShotBreakdown Breakdown;
    local WeaponDamageValue MinDamage, MaxDamage;
    local int Chance, AllowsShield;
    local float Armor, Low, High, Health;

    Chance = Clamp(Shot.GetShotBreakdown(Target, Breakdown), 0, 100);
    if (Chance < default.MinimumHitChance)
        return 0.0;
    Shot.GetDamagePreview(Target.PrimaryTarget, MinDamage, MaxDamage, AllowsShield);
    Armor = Enemy.GetArmorMitigationForUnitFlag();
    if (AbilityIgnoresArmor(Shot.GetMyTemplate()))
        Armor = 0.0;
    Low = PreviewDamageAfterArmor(MinDamage.Damage, Armor, MinDamage.Pierce, 1);
    High = PreviewDamageAfterArmor(MaxDamage.Damage, Armor, MaxDamage.Pierce, 1);
    Health = Enemy.GetCurrentStat(eStat_HP);
    if (AllowsShield > 0)
        Health += Enemy.GetCurrentStat(eStat_ShieldHP);
    if (Health <= 0.0 || High < Low || Low < 0.0)
        return -1.0;
    return float(Chance) * 0.005 * (FMin(Health, Low) + FMin(Health, High)) / Health;
}

/** Only another soldier's best current shot at the protected enemy is lost.
 * The operator's own attack competes directly in ChooseAction. Missing or
 * excessive cache data returns -1, withholding the new control preference.
 */
private static function float StasisBlockedFire(XComGameState_Unit SourceUnit,
    XComGameState_Unit Enemy, const out array<XComGameState_Unit> Soldiers)
{
    local XComGameState_Unit Ally;
    local XComGameState_Ability Shot;
    local GameRulesCache_Unit Cache;
    local AvailableAction Candidate;
    local AvailableTarget Target;
    local int Checks;
    local float Share, Best;

    Best = 0.0;
    Checks = 0;
    foreach Soldiers(Ally)
    {
        if (Ally == SourceUnit || !Ally.IsAbleToAct() || !Ally.IsEnemyUnit(Enemy))
            continue;
        if (!`TACTICALRULES.GetGameRulesCache_Unit(Ally.GetReference(), Cache)
            || Cache.AvailableActions.Length > 128)
            return -1.0;
        foreach Cache.AvailableActions(Candidate)
        {
            if (!Candidate.bInputTriggered || Candidate.bFreeAim || Candidate.AvailableCode != 'AA_Success')
                continue;
            Shot = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Candidate.AbilityObjectRef.ObjectID));
            if (Shot == none || Shot.bRemoved || Shot.OwnerStateObject.ObjectID != Ally.ObjectID
                || default.AttackAbilities.Find(Shot.GetMyTemplateName()) == INDEX_NONE
                || !IsStasisComparisonShot(Shot.GetMyTemplate()))
                continue;
            if (Candidate.AvailableTargets.Length > 32)
                return -1.0;
            foreach Candidate.AvailableTargets(Target)
            {
                if (Target.PrimaryTarget.ObjectID != Enemy.ObjectID || Target.AdditionalTargets.Length != 0)
                    continue;
                if (Checks >= 16)
                    return -1.0;
                ++Checks;
                Share = StasisFireShare(Shot, Target, Enemy);
                if (Share < 0.0)
                    return -1.0;
                Best = FMax(Best, Share);
            }
        }
    }
    return Best;
}

/** Price at most one threatened wound in ranking points. A full shield can
 * absorb the projected hit. Exposure is a cover/distance weight, not accuracy.
 * The 78-point ceiling less 6 for the AP is a one-turn planning heuristic.
 */
static function float StasisWoundValue(float Risk, float Damage, float Health,
    float MaxHealth, float Shield)
{
    local float Severity, Vulnerability;

    if (Health <= 0.0 || MaxHealth <= Health || Damage <= Shield || Shield < 0.0 || Risk < 6.0)
        return 0.0;
    Severity = FClamp((Damage - Shield) / Health, 0.0, 1.0);
    Vulnerability = FClamp(1.5 * (1.0 - Health / MaxHealth), 0.0, 1.0);
    return FMax(0.0, 78.0 * FMin(1.0, Risk / 16.0) * Severity * Vulnerability - 6.0);
}

/** Require a recognized melee weapon already in striking range. The full
 * movement envelope alone cannot prove a path around an obstruction.
 */
private static function float StasisMeleeDamage(XComGameState_Unit Ally, XComGameState_Unit Enemy,
    XComGameState_Ability Strike, float StrikeTiles, int HistoryIndex)
{
    local X2WeaponTemplate Weapon;
    local X2AbilityTemplate Template;
    local float Damage;

    if (Strike == none || StrikeTiles <= 0.0
        || class'APX_MissionPlanner'.static.TileDistance(Ally.TileLocation, Enemy.TileLocation) > StrikeTiles)
        return -1.0;
    Weapon = class'APX_FlankForecast'.static.SourceTemplate(Enemy, Strike, HistoryIndex);
    Template = Strike.GetMyTemplate();
    if (Weapon == none || Weapon.BaseDamage.Damage <= 0 || Template == none
        || Template.AbilityMultiTargetStyle != none
        || (class'APX_FlankForecast'.static.ReadEffectFlags(Template.AbilityTargetEffects, Weapon)
            & class'APX_FlankForecast'.const.Damage) == 0)
        return -1.0;
    Damage = class'APX_EnemyKnowledge'.static.MeanWeaponDamage(Weapon.BaseDamage.Damage, Weapon.BaseDamage.PlusOne);
    return PreviewDamageAfterArmor(Damage, Ally.GetArmorMitigationForUnitFlag(),
        float(Max(0, Weapon.BaseDamage.Pierce)), 1);
}

/** Read one potential new attack from the qualified source. Already active
 * area effects and their marks are independent of this forecast. Never infer
 * cancellation, available enemy AP or a specific target from geometry.
 */
private static function ReadStasisThreat(XComGameState_Unit Enemy,
    const out array<XComGameState_Unit> Soldiers, const out array<StateObjectReference> VisibleEnemies,
    int HistoryIndex, out StasisThreat Forecast)
{
    local XComGameState_Unit Ally;
    local XComGameState_Ability Strike;
    local float Health, MaxHealth, Shield, Risk, Damage, Value, Reach, StrikeTiles;
    local bool bMelee;

    bMelee = Enemy.IsMeleeOnly();
    Reach = -2.0;
    if (bMelee)
    {
        Reach = class'APX_MissionPlanner'.static.GetMeleeThreatReach(Enemy, Strike, StrikeTiles);
        if (Reach < 0.0)
        {
            Forecast.bPartial = true;
            return;
        }
    }
    foreach Soldiers(Ally)
    {
        Health = Ally.GetCurrentStat(eStat_HP);
        MaxHealth = Ally.GetMaxStat(eStat_HP);
        if (Health <= 0.0 || MaxHealth <= Health || Ally.IsConcealed())
            continue;
        if (bMelee)
            Damage = StasisMeleeDamage(Ally, Enemy, Strike, StrikeTiles, HistoryIndex);
        else
            Damage = class'APX_FlankForecast'.static.EstimateStandingShotDamage(
                Ally, Enemy, Ally.TileLocation, HistoryIndex, VisibleEnemies);
        if (Damage < 0.0)
            Forecast.bPartial = true;
        if (Damage <= 0.0)
            continue;
        Shield = Ally.GetCurrentStat(eStat_ShieldHP);
        Risk = class'APX_MissionPlanner'.static.ThreatRiskAtTile(Ally, Enemy, Ally.TileLocation, Reach);
        Value = StasisWoundValue(Risk, Damage, Health, MaxHealth, Shield);
        if (Value > Forecast.Value || (Value > 0.0 && Value == Forecast.Value && Ally.ObjectID < Forecast.UnitID))
        {
            Forecast.UnitID = Ally.ObjectID;
            Forecast.Value = Value;
            Forecast.Risk = Risk;
            Forecast.Damage = Damage;
            Forecast.Health = Health;
            Forecast.Shield = Shield;
        }
    }
}

/** Replace the old estimate only when a stronger one-turn case survives the
 * lost allied shot. Never add two estimates of the same prevented attack.
 */
private static function float CompareStasisThreat(XComGameState_Unit SourceUnit,
    XComGameState_Unit Enemy, const out array<StateObjectReference> VisibleEnemies,
    out array<XComGameState_Unit> Soldiers, float BaseValue, out string Detail)
{
    local StasisThreat Forecast;
    local int HistoryIndex;
    local float BlockedFire, Value;
    local string Reason;

    Detail = "reason=roster_unavailable";
    if (`XCOMHISTORY == none || `TACTICALRULES == none)
        return BaseValue;
    if (Soldiers.Length == 0)
        ReadStasisSquad(Soldiers);
    if (Soldiers.Length > 8 || Soldiers.Find(SourceUnit) == INDEX_NONE)
        return BaseValue;
    HistoryIndex = `XCOMHISTORY.GetCurrentHistoryIndex();
    ReadStasisThreat(Enemy, Soldiers, VisibleEnemies, HistoryIndex, Forecast);
    Value = BaseValue;
    Reason = "base_control";
    BlockedFire = -1.0;
    if (Forecast.Value > FMax(0.0, BaseValue))
    {
        BlockedFire = StasisBlockedFire(SourceUnit, Enemy, Soldiers);
        Reason = "fire_unknown";
        if (BlockedFire >= 0.0)
        {
            Reason = "blocked_fire";
            if (Forecast.Value * (1.0 - BlockedFire) > FMax(0.0, BaseValue))
            {
                Value = Forecast.Value * (1.0 - BlockedFire);
                Reason = "wounded_ally";
            }
        }
    }
    if (HistoryIndex != `XCOMHISTORY.GetCurrentHistoryIndex())
    {
        Detail = "reason=history_changed";
        return BaseValue;
    }
    Detail = "reason=" $ Reason @ "threatened=" $ Forecast.UnitID @ "source_risk=" $ Forecast.Risk
        @ "hit_damage=" $ Forecast.Damage @ "hp=" $ Forecast.Health @ "shield=" $ Forecast.Shield
        @ "partial=" $ Forecast.bPartial @ "wound_value=" $ Forecast.Value @ "blocked_share=" $ BlockedFire;
    return Value;
}

/** Score only a current native primary target of a confirmed Stasis template.
 * StasisShield friendlies, already disabled enemies and reclaimable soldiers
 * are not supported. TargetIsValidForAbility checks effect damage immunities
 * without applying effects. Gate records qualification or the stage of rejection.
 */
private static function float ScoreStasisTarget(XComGameState_Unit SourceUnit,
    XComGameState_Ability Ability, AvailableTarget Target, XComGameState_Unit TargetUnit,
    const out array<StateObjectReference> VisibleEnemies, out string Gate,
    out array<XComGameState_Unit> Soldiers, out string Detail)
{
    local X2Effect_Stasis Stasis;
    local float Risk, Utility;

    Gate = "target_ineligible";
    Detail = "reason=not_eligible";
    if (SourceUnit == none || Ability == none || TargetUnit == none
        || SourceUnit.IsConcealed() || TargetUnit.GetMyTemplate() == none
        || Target.AdditionalTargets.Length != 0
        || Target.PrimaryTarget.ObjectID != TargetUnit.ObjectID
        || !IsVisibleHostile(SourceUnit, TargetUnit, VisibleEnemies)
        || TargetUnit.bRemoved || TargetUnit.bRemovedFromPlay || TargetUnit.IsChosen()
        || TargetUnit.IsInStasis() || TargetUnit.IsImpaired()
        || TargetUnit.IsStunned() || TargetUnit.IsPanicked() || TargetUnit.IsUnconscious()
        || TargetUnit.IsDazed() || TargetUnit.IsFrozen() || TargetUnit.IsInVoidConduit()
        || TargetUnit.IsUnitAffectedByEffectName(class'X2Effect_Stasis'.default.EffectName)
        || IsReclaimableControlledSquadmate(SourceUnit, TargetUnit)
        || `XWORLD == none)
        return -10000.0;

    Stasis = X2Effect_Stasis(Ability.GetMyTemplate().AbilityTargetEffects[1]);
    Gate = "effect_target_rejected";
    if (Stasis == none || !Stasis.TargetIsValidForAbility(TargetUnit, SourceUnit, Ability))
        return -10000.0;
    Risk = class'APX_MissionPlanner'.static.ThreatRiskAtTile(
        SourceUnit, TargetUnit, SourceUnit.TileLocation);
    Utility = ScoreStasisUtility(Risk, TargetUnit.GetCurrentStat(eStat_HP)
        / FMax(1.0, TargetUnit.GetMaxStat(eStat_HP)), 1);
    Utility = CompareStasisThreat(SourceUnit, TargetUnit, VisibleEnemies, Soldiers, Utility, Detail);
    Detail = Detail @ "operator_risk=" $ Risk;
    Gate = "utility_rejected";
    if (Utility > -1000.0)
        Gate = "qualified";
    return Utility;
}

/** Validate the native melee path and expose it without another native search.
 * An action with no movement yields the source tile and an empty path.
 * On failure ignore the landing tile and penalty.
 */
static function bool HasRequiredMeleePath(XComGameState_Unit SourceUnit,
    XComGameState_BaseObject TargetState, X2AbilityTemplate AbilityTemplate,
    array<StateObjectReference> VisibleEnemies, out float RiskPenalty, optional out TTile AttackTile,
    optional out array<TTile> ValidatedMeleePath)
{
    local array<TTile> Destinations, Path;
    local XGUnit UnitVisualizer;
    local XComGameState_Unit TargetUnit;
    local X2AbilityToHitCalc_StandardAim MeleeCalc;
    local int Index;
    local float StartSupport;
    local bool bRequireSupport;

    RiskPenalty = 0.0;
    ValidatedMeleePath.Length = 0;
    if (SourceUnit == none || TargetState == none || AbilityTemplate == none)
        return false;
    AttackTile = SourceUnit.TileLocation;
    TargetUnit = XComGameState_Unit(TargetState);
    // The native counterattack conversion can also defeat a guaranteed melee
    // preview. Check the visible capability before stationary/path shortcuts;
    // never inspect the enemy's private once-per-turn counter value.
    MeleeCalc = X2AbilityToHitCalc_StandardAim(AbilityTemplate.AbilityToHitCalc);
    if (TargetUnit != none && MeleeCalc != none && MeleeCalc.bMeleeAttack
        && class'APX_EnemyKnowledge'.static.HasMeleeCounter(TargetUnit))
        return false;
    if (AbilityTemplate.TargetingMethod == none || !AbilityTemplate.TargetingMethod.default.ProvidesPath)
        return true;
    if (AbilityTemplate.AbilityTargetStyle == none
        || !AbilityTemplate.AbilityTargetStyle.IsA('X2AbilityTarget_MovingMelee'))
        return false;

    UnitVisualizer = XGUnit(SourceUnit.GetVisualizer());
    if (UnitVisualizer == none || UnitVisualizer.m_kReachableTilesCache == none)
        return false;
    UnitVisualizer.m_kReachableTilesCache.UpdateTileCacheIfNeeded();
    if (!class'X2AbilityTarget_MovingMelee'.static.SelectAttackTile(
        SourceUnit, TargetState, AbilityTemplate, Destinations) || Destinations.Length == 0)
        return false;
    if (Destinations[0] == SourceUnit.TileLocation)
        return true;

    // A moving attack must obey the same formation and visible-terrain
    // limits as a normal combat move, even when the target is a likely kill.
    bRequireSupport = !class'APX_MissionPlanner'.static.ShouldEvacuate(SourceUnit);
    StartSupport = class'APX_MissionPlanner'.static.NearestSupportDistance(
        SourceUnit, SourceUnit.TileLocation);
    if (!class'APX_MissionPlanner'.static.IsKnownCombatTile(Destinations[0])
        || !class'APX_MissionPlanner'.static.IsSupportedCombatDestination(SourceUnit, Destinations[0])
        || (bRequireSupport && !class'APX_MissionPlanner'.static.IsSupportedAdvanceDestination(
            StartSupport, class'APX_MissionPlanner'.static.NearestSupportDistance(SourceUnit, Destinations[0]))))
        return false;

    // This is the same destination/path selection used by ActivateAbility_Internal
    // when an AI activates a moving-melee ability without a supplied path.
    if (!UnitVisualizer.m_kReachableTilesCache.BuildPathToTile(Destinations[0], Path)
        || Path.Length < 2)
        return false;
    for (Index = 1; Index < Path.Length; ++Index)
    {
        if (class'APX_HazardKnowledge'.static.HasBlockingHazard(SourceUnit, Path[Index])
            || !class'APX_MissionPlanner'.static.IsKnownCombatTile(Path[Index])
            || !class'X2TacticalVisibilityHelpers'.static.CanSquadSeeLocation(
                SourceUnit.ControllingPlayer.ObjectID, Path[Index])
            || (bRequireSupport && !class'APX_MissionPlanner'.static.IsSupportedAdvanceStep(
                StartSupport, class'APX_MissionPlanner'.static.NearestSupportDistance(SourceUnit, Path[Index]))))
            return false;
    }
    // Melee spends its own AP and can strand the attacker beside other aliens.
    // Account for all squad-visible threats at the actual native attack tile.
    RiskPenalty = class'APX_MissionPlanner'.static.ExposureRisk(
        SourceUnit, Destinations[0], VisibleEnemies) * 0.65;
    AttackTile = Destinations[0];
    ValidatedMeleePath = Path;
    return true;
}

static function bool IsVisibleHostile(XComGameState_Unit SourceUnit,
    XComGameState_Unit TargetUnit, const out array<StateObjectReference> VisibleEnemies)
{
    return TargetUnit != none && TargetUnit.IsAlive() && !TargetUnit.IsIncapacitated()
        && !TargetUnit.GetMyTemplate().bIsCosmetic && !TargetUnit.IsCivilian()
        && TargetUnit.GetMyTemplateName() != 'HostileVIPCivilian'
        && SourceUnit.IsEnemyUnit(TargetUnit)
        && VisibleEnemies.Find('ObjectID', TargetUnit.ObjectID) != INDEX_NONE;
}

static function bool AdditionalTargetsAreSafe(XComGameState_Unit SourceUnit,
    AvailableTarget Target, const out array<StateObjectReference> VisibleEnemies)
{
    local StateObjectReference TargetRef;
    local XComGameState_Unit TargetUnit;

    foreach Target.AdditionalTargets(TargetRef)
    {
        TargetUnit = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(TargetRef.ObjectID));
        if (!IsVisibleHostile(SourceUnit, TargetUnit, VisibleEnemies)
            || IsReclaimableControlledSquadmate(SourceUnit, TargetUnit))
            return false;
    }
    return true;
}

// Stock damage previews report raw damage separately from armour and piercing.
// Burst-fire previews aggregate shots, so apply mitigation per shot. Ignoring
// later shred is conservative and avoids claiming a kill that armour prevents.
static function float PreviewDamageAfterArmor(float Damage, float Armor,
    float Pierce, int Shots)
{
    Shots = Max(1, Shots);
    if (Damage <= 0.0)
        return 0.0;
    return FMax(1.0, Damage / float(Shots)
        - FMax(0.0, Armor - Pierce / float(Shots))) * float(Shots);
}

static function bool AbilityIgnoresArmor(X2AbilityTemplate AbilityTemplate)
{
    local X2Effect Effect;
    local X2Effect_ApplyWeaponDamage DamageEffect;

    foreach AbilityTemplate.AbilityTargetEffects(Effect)
    {
        DamageEffect = X2Effect_ApplyWeaponDamage(Effect);
        if (DamageEffect != none && DamageEffect.bIgnoreArmor)
            return true;
    }
    return false;
}

// A range-based estimate, not a prediction of the hidden damage roll. The
// guaranteed case is exact for the supplied preview; intermediate rolls use a
// uniform approximation and intentionally omit critical-hit luck.
static function float EstimatedKillChance(float MinDamage, float MaxDamage,
    float Health, float HitChance)
{
    if (Health <= 0.0 || MaxDamage <= 0.0)
        return 0.0;
    if (MinDamage >= Health)
        return FClamp(HitChance, 0.0, 100.0) / 100.0;
    if (MaxDamage < Health)
        return 0.0;
    return FClamp(HitChance, 0.0, 100.0) / 100.0
        * FClamp((MaxDamage - Health + 1.0) / (MaxDamage - MinDamage + 1.0), 0.0, 1.0);
}

/** Use the extended threat budget only for the direct single-target ranker. */
private static function float BoundedKillThreat(float Threat, bool bDirectTarget)
{
    if (bDirectTarget)
        return FClamp(Threat, 0.6, 1.925);
    return FClamp(Threat, 0.6, 1.5);
}

/** Rank damage once using the existing weights. A confirmed single shot
 * supplies unconditional HP loss and kill fraction, including known zeros.
 * Other callers retain the capped endpoint estimate. HitChance is a percent.
 */
static function float ScoreDamage(float MinDamage, float MaxDamage,
    float Health, float HitChance, float Threat, float WoundFraction,
    optional bool bPriced, optional float ExpectedDamage, optional float KillChance,
    optional bool bDirectTarget)
{
    local float Chance;

    if (MaxDamage <= 0.0 || Health <= 0.0)
        return -10000.0;
    Chance = FClamp(HitChance, 0.0, 100.0) / 100.0;
    // Cap each endpoint separately: a pistol that finishes a wounded alien
    // should not lose to a high-damage attack wasting most of its damage.
    if (!bPriced)
    {
        ExpectedDamage = (FMin(Health, MinDamage) + FMin(Health, MaxDamage)) * 0.5 * Chance;
        KillChance = EstimatedKillChance(MinDamage, MaxDamage, Health, HitChance);
    }
    return 5.0 + ExpectedDamage * 8.0 + KillChance * 65.0 * BoundedKillThreat(Threat, bDirectTarget)
        + Chance * (4.0 + FClamp(WoundFraction, 0.0, 1.0) * 8.0);
}

// The preview aggregates Rapid Fire / Fan Fire damage, but their hit rolls
// remain independent. Do not value two required hits like one guaranteed hit.
// When partial-hit damage might suffice, use a conservative all-hits estimate;
// when every individual hit is lethal, use the chance of at least one hit.
static function float BurstKillChance(float MinDamage, float MaxDamage,
    float Health, float HitChance, int Shots)
{
    local float Chance, AllHit, AllMiss;

    Chance = FClamp(HitChance, 0.0, 100.0) / 100.0;
    AllHit = Chance;
    AllMiss = 1.0 - Chance;
    if (Shots >= 2)
    {
        AllHit *= Chance;
        AllMiss *= 1.0 - Chance;
    }
    if (Shots >= 3)
    {
        AllHit *= Chance;
        AllMiss *= 1.0 - Chance;
    }
    if (Shots > 3)
        return 0.0;
    if (MinDamage / float(Max(1, Shots)) >= Health)
        return 1.0 - AllMiss;
    return EstimatedKillChance(MinDamage, MaxDamage, Health, 100.0) * AllHit;
}

// This is the same historical ownership lookup used by the stock mind-control
// removal effect. Read only ownership of a currently visible affected unit,
// never its old position or other hidden contacts.
static function bool WasControlledByPlayerBeforeEffect(XComGameState_Unit UnitState,
    XComGameState_Effect EffectState, int PlayerID)
{
    local XComGameState_Effect OriginalEffect;
    local XComGameState OriginalState;
    local XComGameState_Unit PreviousUnit;

    if (UnitState == none || EffectState == none || PlayerID <= 0)
        return false;
    OriginalEffect = XComGameState_Effect(`XCOMHISTORY.GetOriginalGameStateRevision(EffectState.ObjectID));
    if (OriginalEffect == none)
        return false;
    OriginalState = OriginalEffect.GetParentGameState();
    if (OriginalState == none || OriginalState.HistoryIndex <= 0)
        return false;
    PreviousUnit = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(
        UnitState.ObjectID,, OriginalState.HistoryIndex - 1));
    return PreviousUnit != none && PreviousUnit.ControllingPlayer.ObjectID == PlayerID;
}

// Prevent friendly fire against temporarily hostile squadmates who can be
// recovered by removing their active mind-control source. Only the visible
// target's current effect links and its earlier ownership are examined; no
// hidden source position, readiness, AI intent or resource is inspected.
static function bool IsReclaimableControlledSquadmate(XComGameState_Unit SourceUnit,
    XComGameState_Unit TargetUnit)
{
    local StateObjectReference EffectRef;
    local XComGameState_Effect EffectState;
    local X2Effect_Persistent EffectTemplate;

    if (SourceUnit == none || TargetUnit == none
        || SourceUnit.ControllingPlayer.ObjectID <= 0
        || !SourceUnit.IsEnemyUnit(TargetUnit) || !TargetUnit.IsMindControlled())
        return false;
    foreach TargetUnit.AffectedByEffects(EffectRef)
    {
        EffectState = XComGameState_Effect(`XCOMHISTORY.GetGameStateForObjectID(EffectRef.ObjectID));
        if (EffectState == none || EffectState.bRemoved
            || EffectState.ApplyEffectParameters.TargetStateObjectRef.ObjectID != TargetUnit.ObjectID)
            continue;
        EffectTemplate = EffectState.GetX2Effect();
        if (X2Effect_MindControl(EffectTemplate) != none
            && EffectTemplate.bRemoveWhenSourceDies
            && WasControlledByPlayerBeforeEffect(TargetUnit, EffectState,
                SourceUnit.ControllingPlayer.ObjectID))
            return true;
    }
    return false;
}

// Count actual active links on visible contacts, rather than valuing an enemy
// merely because its character template can create zombies or mind control.
// A death-linked zombie is not also counted as a rescued ally if both effects
// exist on it. No source effect is removed here; the game resolves every result.
static function GetKnownSourceBenefits(XComGameState_Unit SourceUnit,
    XComGameState_Unit Enemy, out int ReleasedAllies, out int LinkedEnemies,
    optional out string LinkIDs, optional const out array<StateObjectReference> DirectTargets)
{
    local array<StateObjectReference> VisibleEnemies;
    local array<int> CountedTargets;
    local StateObjectReference TargetRef, EffectRef, KillLinkedRef;
    local XComGameState_Unit LinkedUnit;
    local XComGameState_Effect EffectState;
    local X2Effect_Persistent EffectTemplate;
    local bool bCanEndZombie, bReleased, bLinked;
    local int Index, PlayerID;

    ReleasedAllies = 0;
    LinkedEnemies = 0;
    LinkIDs = "";
    if (SourceUnit == none || Enemy == none)
        return;
    PlayerID = SourceUnit.ControllingPlayer.ObjectID;
    class'X2TacticalVisibilityHelpers'.static.GetAllVisibleEnemiesForPlayer(PlayerID, VisibleEnemies);
    if (!IsVisibleHostile(SourceUnit, Enemy, VisibleEnemies))
        return;
    KillLinkedRef = Enemy.FindAbility('KillSiredZombies');
    bCanEndZombie = KillLinkedRef.ObjectID > 0;
    for (Index = 0; Index < Min(64, VisibleEnemies.Length); ++Index)
    {
        TargetRef = VisibleEnemies[Index];
        if (TargetRef.ObjectID == Enemy.ObjectID || CountedTargets.Find(TargetRef.ObjectID) != INDEX_NONE)
            continue;
        LinkedUnit = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(TargetRef.ObjectID));
        if (LinkedUnit == none || !LinkedUnit.IsAlive() || LinkedUnit.IsIncapacitated()
            || LinkedUnit.bRemovedFromPlay || LinkedUnit.GetMyTemplate().bIsCosmetic
            || !SourceUnit.IsEnemyUnit(LinkedUnit))
            continue;
        bReleased = false;
        bLinked = false;
        foreach LinkedUnit.AffectedByEffects(EffectRef)
        {
            EffectState = XComGameState_Effect(`XCOMHISTORY.GetGameStateForObjectID(EffectRef.ObjectID));
            if (EffectState == none || EffectState.bRemoved
                || EffectState.ApplyEffectParameters.SourceStateObjectRef.ObjectID != Enemy.ObjectID
                || EffectState.ApplyEffectParameters.TargetStateObjectRef.ObjectID != LinkedUnit.ObjectID)
                continue;
            EffectTemplate = EffectState.GetX2Effect();
            if (EffectTemplate == none)
                continue;
            if (bCanEndZombie && EffectTemplate.EffectName == class'X2Ability_Sectoid'.default.SireZombieLinkName)
                bLinked = true;
            if (X2Effect_MindControl(EffectTemplate) != none && EffectTemplate.bRemoveWhenSourceDies
                && LinkedUnit.IsMindControlled()
                && WasControlledByPlayerBeforeEffect(LinkedUnit, EffectState, PlayerID))
                bReleased = true;
        }
        // Preserve the actual relationship even when that zombie is also
        // inside the blast. It cannot earn a second independent kill bonus.
        if (bLinked)
            LinkIDs $= "z" $ LinkedUnit.ObjectID $ ",";
        else if (bReleased)
            LinkIDs $= "a" $ LinkedUnit.ObjectID $ ",";
        if (bLinked && DirectTargets.Find('ObjectID', LinkedUnit.ObjectID) != INDEX_NONE)
        {
            CountedTargets.AddItem(TargetRef.ObjectID);
            continue;
        }
        if (bLinked)
            ++LinkedEnemies;
        else if (bReleased)
            ++ReleasedAllies;
        if (bLinked || bReleased)
            CountedTargets.AddItem(TargetRef.ObjectID);
    }
}

// A source kill can remove further enemies or restore a controlled squadmate.
// This bounded benefit is conditional on the actual attack's kill estimate;
// restoration does not promise immediate AP: the stock effect clears the old
// budget, then grants a fresh one only when the restored owner is on turn.
static function float ScoreSourceBenefits(float KillChance, int ReleasedAllies, int LinkedEnemies)
{
    return FClamp(KillChance, 0.0, 1.0)
        * FMin(90.0, float(Max(0, ReleasedAllies)) * 45.0 + float(Max(0, LinkedEnemies)) * 25.0);
}

/** Resolve one current active effect ID supplied by the caller's bounded
 * applied/affected list. No historical or prospective enemy data.
 */
private static function XComGameState_Effect ReadBindLink(XComGameStateHistory History, int EffectID)
{
    local XComGameState_Effect EffectState;
    if (History == none || EffectID <= 0)
        return none;
    EffectState = XComGameState_Effect(History.GetGameStateForObjectID(EffectID));
    if (EffectState == none || EffectState.ObjectID != EffectID || EffectState.bRemoved
        || EffectState.GetX2Effect() == none)
        return none;
    return EffectState;
}

/** Recognize the supported stock bound status implementation, not just its
 * name. Non-null callbacks are declarations, not proof of arbitrary mod code.
 */
private static function bool IsActiveBindChild(X2Effect_Persistent EffectTemplate)
{
    local X2Effect_PersistentStatChange Bound;
    local int Index, MobilityChanges;

    if (EffectTemplate == none || EffectTemplate.Class != class'X2Effect_PersistentStatChange')
        return false;
    Bound = X2Effect_PersistentStatChange(EffectTemplate);
    if (Bound.EffectName != class'X2AbilityTemplateManager'.default.BoundName
        || Bound.EffectAddedFn == none || Bound.EffectRemovedFn == none
        || Bound.m_aStatChanges.Length > 32)
        return false;
    MobilityChanges = 0;
    for (Index = 0; Index < Bound.m_aStatChanges.Length; ++Index)
    {
        if (Bound.m_aStatChanges[Index].StatType != eStat_Mobility)
            continue;
        if (Bound.m_aStatChanges[Index].ModOp != MODOP_PostMultiplication
            || Bound.m_aStatChanges[Index].StatAmount < 0.0
            || Bound.m_aStatChanges[Index].StatAmount >= 1.0)
            return false;
        ++MobilityChanges;
    }
    return MobilityChanges == 1;
}

/** Verify both current victim-side identities, exact source/target and the
 * shared applying ability reference. Ambiguous duplicate or foreign bound
 * effects cannot establish that this particular sustain would free the ally.
 */
private static function bool HasActiveBindChild(XComGameStateHistory History,
    XComGameState_Unit Enemy, XComGameState_Unit Victim, XComGameState_Effect SustainState)
{
    local XComGameState_Effect EffectState;
    local X2Effect_Persistent EffectTemplate;
    local StateObjectReference EffectRef;
    local int BoundCount, SustainCount, AbilityID;
    local XComGameState_Ability ApplyingAbility;

    if (Victim.AffectedByEffects.Length > 64)
        return false;
    AbilityID = SustainState.ApplyEffectParameters.AbilityStateObjectRef.ObjectID;
    if (AbilityID <= 0)
        return false;
    ApplyingAbility = XComGameState_Ability(History.GetGameStateForObjectID(AbilityID));
    if (ApplyingAbility == none || ApplyingAbility.OwnerStateObject.ObjectID != Enemy.ObjectID)
        return false;
    BoundCount = 0;
    SustainCount = 0;
    foreach Victim.AffectedByEffects(EffectRef)
    {
        EffectState = ReadBindLink(History, EffectRef.ObjectID);
        if (EffectState == none)
            return false;
        EffectTemplate = EffectState.GetX2Effect();
        if (EffectTemplate.IsA('X2Effect_ViperBindSustained')
            || EffectTemplate.EffectName == SustainState.GetX2Effect().EffectName)
        {
            if (EffectState.ObjectID != SustainState.ObjectID)
                return false;
            ++SustainCount;
        }
        if (EffectTemplate.EffectName != class'X2AbilityTemplateManager'.default.BoundName)
            continue;
        if (!IsActiveBindChild(EffectTemplate)
            || EffectState.ApplyEffectParameters.SourceStateObjectRef.ObjectID != Enemy.ObjectID
            || EffectState.ApplyEffectParameters.TargetStateObjectRef.ObjectID != Victim.ObjectID
            || EffectState.ApplyEffectParameters.AbilityStateObjectRef.ObjectID != AbilityID
            || Enemy.AppliedEffects.Find('ObjectID', EffectState.ObjectID) == INDEX_NONE)
            return false;
        ++BoundCount;
    }
    return BoundCount == 1 && SustainCount == 1;
}

/** Read one supported live sustain from the visible enemy's own applied
 * links (64 max), with a matching currently owned living victim. Return
 * zero on incomplete, contradictory or unsupported evidence; do not sum
 * prior damage, predict removal callbacks or grant any action points.
 * Only a positive result permits use of the optional matching sustain.
 */
static function int ReadBindReleaseThreshold(XComGameState_Unit Attacker, XComGameState_Unit Enemy,
    optional out XComGameState_Effect ActiveBind)
{
    local XComGameStateHistory History;
    local XComGameState_Effect EffectState;
    local X2Effect_ViperBindSustained Sustain;
    local X2Effect_Persistent EffectTemplate;
    local XComGameState_Unit Victim;
    local StateObjectReference EffectRef;
    local int HistoryIndex, PlayerID, Threshold;

    History = `XCOMHISTORY;
    if (History == none || `TACTICALRULES == none || Attacker == none || Enemy == none
        || Attacker.ObjectID == Enemy.ObjectID || !Attacker.IsAbleToAct()
        || Attacker.bRemoved || Attacker.bRemovedFromPlay || Attacker.IsCivilian()
        || !Enemy.IsAlive() || Enemy.bRemoved || Enemy.bRemovedFromPlay
        || Enemy.GetMyTemplate() == none || Enemy.GetMyTemplate().bIsCosmetic
        || Enemy.AppliedEffects.Length > 64 || !Attacker.IsEnemyUnit(Enemy))
        return 0;
    PlayerID = Attacker.GetAssociatedPlayerID();
    if (PlayerID <= 0 || PlayerID != `TACTICALRULES.GetLocalClientPlayerObjectID()
        || Attacker.GetTeam() != eTeam_XCom)
        return 0;
    HistoryIndex = History.GetCurrentHistoryIndex();
    if (History.GetGameStateForObjectID(Attacker.ObjectID) != Attacker
        || History.GetGameStateForObjectID(Enemy.ObjectID) != Enemy)
        return 0;

    Threshold = 0;
    foreach Enemy.AppliedEffects(EffectRef)
    {
        EffectState = ReadBindLink(History, EffectRef.ObjectID);
        if (EffectState == none
            || EffectState.ApplyEffectParameters.SourceStateObjectRef.ObjectID != Enemy.ObjectID)
            return 0;
        EffectTemplate = EffectState.GetX2Effect();
        if (!EffectTemplate.IsA('X2Effect_ViperBindSustained'))
            continue;
        if (Threshold > 0 || EffectTemplate.Class != class'X2Effect_ViperBindSustained')
            return 0;
        Sustain = X2Effect_ViperBindSustained(EffectTemplate);
        if (Sustain.FragileAmount <= 0 || Sustain.EffectName == '' || Sustain.SustainedAbilityName == ''
            || Sustain.EffectsToRemoveFromTarget.Length > 32
            || Sustain.EffectsToRemoveFromTarget.Find(
                class'X2AbilityTemplateManager'.default.BoundName) == INDEX_NONE)
            return 0;
        Victim = XComGameState_Unit(History.GetGameStateForObjectID(
            EffectState.ApplyEffectParameters.TargetStateObjectRef.ObjectID));
        if (Victim == none || Victim.ObjectID == Attacker.ObjectID || Victim.ObjectID == Enemy.ObjectID
            || Victim.GetAssociatedPlayerID() != PlayerID || Victim.GetTeam() != eTeam_XCom
            || !Attacker.IsFriendlyUnit(Victim) || !Victim.IsAlive() || Victim.IsCivilian() || Victim.bRemoved
            || Victim.bRemovedFromPlay || Victim.GetMyTemplate() == none
            || Victim.GetMyTemplate().bIsCosmetic
            || !HasActiveBindChild(History, Enemy, Victim, EffectState))
            return 0;
        ActiveBind = EffectState;
        Threshold = Sustain.FragileAmount;
    }
    if (History != `XCOMHISTORY || History.GetCurrentHistoryIndex() != HistoryIndex)
        return 0;
    return Threshold;
}

/** Resolve the source's own immobilization to the very same live Bind as
 * the victim's two effects. Only this stock stat change may bypass the
 * direct-shot tick and source-death exclusions. Never run its callbacks.
 */
static function XComGameState_Effect ReadBindingSource(XComGameState_Unit Attacker,
    XComGameState_Unit Enemy, XComGameState_Effect Child)
{
    local XComGameState_Effect Link;
    local X2Effect_ViperBindSustained Sustain;
    local X2Effect_Persistent Effect;

    if (Enemy == none || Child == none || Child.bRemoved
        || Child.ApplyEffectParameters.SourceStateObjectRef.ObjectID != Enemy.ObjectID
        || Child.ApplyEffectParameters.TargetStateObjectRef.ObjectID != Enemy.ObjectID
        || Enemy.AppliedEffects.Find('ObjectID', Child.ObjectID) == INDEX_NONE)
        return none;
    Effect = Child.GetX2Effect();
    if (!IsActiveBindChild(Effect) || X2Effect_PersistentStatChange(Effect).m_aStatChanges.Length != 1
        || !Effect.bCanTickEveryAction || !Effect.bInfiniteDuration || !Effect.bRemoveWhenSourceDies
        || Effect.WatchRule != eGameRule_PlayerTurnBegin)
        return none;
    if (ReadBindReleaseThreshold(Attacker, Enemy, Link) <= 0
        || Child.ApplyEffectParameters.AbilityStateObjectRef.ObjectID != Link.ApplyEffectParameters.AbilityStateObjectRef.ObjectID)
        return none;
    Sustain = X2Effect_ViperBindSustained(Link.GetX2Effect());
    if (!Sustain.bInfiniteDuration || !Sustain.bRemoveWhenSourceDies
        || Sustain.WatchRule != eGameRule_PlayerTurnBegin || Sustain.EffectsToRemoveFromSource.Length != 1
        || Sustain.EffectsToRemoveFromSource[0] != Effect.EffectName)
        return none;
    return Link;
}

/** Confirm one normal primary hit damage effect. Stock Shredder implements
 * the ordinary rifle shot; the separate miss-only stock damage effect does
 * not contribute to the hit preview. Reject burst, custom damage preview,
 * moving/area targeting and multiple hit damage declarations.
 */
static function X2Effect_ApplyWeaponDamage BindSingleHitEffect(X2AbilityTemplate Template)
{
    local X2Effect Effect;
    local X2Effect_ApplyWeaponDamage DamageEffect, Selected;

    if (Template == none || Template.AbilityTargetStyle == none
        || Template.AbilityTargetStyle.Class != class'X2AbilityTarget_Single'
        || Template.AbilityMultiTargetStyle != none || Template.AbilityMultiTargetEffects.Length > 0
        || Template.AbilityToHitCalc == none
        || Template.AbilityToHitCalc.Class != class'X2AbilityToHitCalc_StandardAim'
        || Template.DamagePreviewFn != none || Template.bUseThrownGrenadeEffects
        || Template.bUseLaunchedGrenadeEffects || Template.AbilityTargetEffects.Length > 32)
        return none;
    Selected = none;
    foreach Template.AbilityTargetEffects(Effect)
    {
        if (Effect == none)
            return none;
        // These exact stock classes have no immediate HP damage preview.
        if (Effect.Class == class'X2Effect_HoloTarget'
            || Effect.Class == class'X2Effect_Knockback'
            || Effect.Class == class'X2Effect_Persistent')
        {
            if (Effect.bAppliesDamage)
                return none;
            continue;
        }
        if (Effect.Class != class'X2Effect_ApplyWeaponDamage'
            && Effect.Class != class'X2Effect_Shredder')
            return none;
        if (!Effect.bApplyOnHit)
            continue; // Stock miss-only effect contributes no hit preview.
        if (Selected != none || !Effect.bAppliesDamage || Effect.ApplyChanceFn != none
            || Effect.ApplyChance != 0 || Effect.MinStatContestResult != 0
            || Effect.MaxStatContestResult != 0)
            return none;
        DamageEffect = X2Effect_ApplyWeaponDamage(Effect);
        if (DamageEffect == none || DamageEffect.IsExplosiveDamage())
            return none;
        Selected = DamageEffect;
    }
    return Selected;
}

/** One bounded utility for disjoint release outcomes. The full-hit test retains
 * its conservative shield and armor policy. Misses have their own damage proof.
 */
static function float BindReleaseBonus(int Threshold, float MinDamage, float Armor,
    float Pierce, float Shield, int FullHitChance, optional int QualifiedMissChance)
{
    local int ReleaseChance;

    if (Threshold <= 0 || Shield < 0.0 || Armor < 0.0)
        return 0.0;
    ReleaseChance = Clamp(QualifiedMissChance, 0, 100);
    if (MinDamage > 0.0 && Pierce >= 0.0 && Shield == 0.0 && FullHitChance > 0
        && MinDamage - FMax(0.0, Armor - Pierce) >= float(Threshold))
        ReleaseChance += Clamp(FullHitChance, 0, 100);
    return 40.0 * float(Min(ReleaseChance, 100)) / 100.0;
}

/** Shared by the native single-target scan and a read-only reload forecast.
 * Only a verified native shot can include grazes and partial damage rolls.
 * Retain the previous minimum-hit and qualified-miss calculation otherwise.
 * The miss share is diagnostic and never a second bonus on the verified path.
 */
static function float ScoreBindReleaseAttack(XComGameState_Unit Attacker,
    XComGameState_Unit Enemy, XComGameState_Ability Ability, AvailableTarget Target,
    ShotBreakdown Breakdown, int HitChance, WeaponDamageValue MinDamage, float Armor,
    out int BindMissChance, optional APX_ShotOffers VerifiedShot)
{
    local X2Effect_ApplyWeaponDamage DamageEffect;
    local int Threshold, FullHitChance;
    local float Shield, VerifiedBonus;

    BindMissChance = 0;
    if (Attacker == none || Enemy == none || Ability == none
        || Target.PrimaryTarget.ObjectID != Enemy.ObjectID || Target.AdditionalTargets.Length != 0
        || Ability.OwnerStateObject.ObjectID != Attacker.ObjectID
        || Enemy.GetRupturedValue() != 0)
        return 0.0;
    DamageEffect = BindSingleHitEffect(Ability.GetMyTemplate());
    if (DamageEffect == none)
        return 0.0;
    Shield = Enemy.GetCurrentStat(eStat_ShieldHP);
    Threshold = ReadBindReleaseThreshold(Attacker, Enemy);
    if (Threshold <= 0)
        return 0.0;
    if (VerifiedShot != none)
    {
        BindMissChance = VerifiedShot.StandardBindMiss(Threshold, Armor);
        VerifiedBonus = VerifiedShot.StandardBindValue(Threshold, Attacker, Ability, Enemy);
        if (VerifiedBonus >= 0.0)
            return VerifiedBonus;
    }
    else
        BindMissChance = class'APX_BindMiss'.static.QualifiedShare(Attacker, Enemy, Ability,
            Breakdown, HitChance, Threshold, Armor, Shield);
    if (DamageEffect.bIgnoreArmor)
        Armor = 0.0;
    FullHitChance = Min(HitChance,
        Breakdown.ResultTable[eHit_Success] + Breakdown.ResultTable[eHit_Crit]);
    if (VerifiedShot != none)
        FullHitChance = VerifiedShot.StandardHit - Breakdown.ResultTable[eHit_Graze];
    return BindReleaseBonus(Threshold, MinDamage.Damage, Armor, MinDamage.Pierce,
        Shield, FullHitChance, BindMissChance);
}

/** Rank an attack and expose its kill estimate and qualified miss percentage independently.
 * Release and civilian stakes apply only to the native legal single-target scan.
 */
static function float ScoreAttack(XComGameState_Ability Ability,
    AvailableTarget Target, XComGameState_Unit TargetUnit, optional bool bNativeBindRelease,
    optional int CivilianMargin = -1, optional bool bFinalCivilianThreat, optional bool bNearCivilian,
    optional out float KillChance, optional out int BindMissChance,
    optional APX_RegenerationChoice RegenReview, optional APX_ShotOffers DirectShots,
    optional APX_CivilianDelay CivilianDelay, optional out string AttackGate)
{
    local ShotBreakdown Breakdown;
    local WeaponDamageValue MinDamage, MaxDamage;
    local X2AbilityMultiTarget_BurstFire BurstFire;
    local XComGameState_Unit SourceUnit;
    local int HitChance, RawChance, AllowsShield, Shots, ReleasedAllies, LinkedEnemies, FullHitChance;
    local float WoundFraction, RescueKill;
    local bool bDirectTarget;
    local float Armor, RawArmor, Health, MinHPDamage, MaxHPDamage, Threat, Result;
    local APX_ShotOffers VerifiedShot;

    VerifiedShot = none;
    KillChance = 0.0;
    BindMissChance = 0;
    AttackGate = "hit_calculator";
    if (Ability.GetMyTemplate().AbilityToHitCalc == none)
        return -10000.0;
    SourceUnit = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Ability.OwnerStateObject.ObjectID));
    // Prefer disabling/killing the controller and recovering this soldier.
    AttackGate = "protected_squadmate";
    if (IsReclaimableControlledSquadmate(SourceUnit, TargetUnit))
        return -10000.0;
    RawChance = Ability.GetShotBreakdown(Target, Breakdown);
    HitChance = Clamp(RawChance, 0, 100);
    AttackGate = "hit_threshold";
    if (HitChance < default.MinimumHitChance)
        return -10000.0;

    AttackGate = "attack_value";
    Ability.GetDamagePreview(Target.PrimaryTarget, MinDamage, MaxDamage, AllowsShield);
    Armor = TargetUnit.GetArmorMitigationForUnitFlag();
    RawArmor = Armor;
    if (AbilityIgnoresArmor(Ability.GetMyTemplate()))
        Armor = 0.0;
    Shots = 1;
    BurstFire = X2AbilityMultiTarget_BurstFire(Ability.GetMyTemplate().AbilityMultiTargetStyle);
    if (BurstFire != none)
        Shots += BurstFire.NumExtraShots;
    MinHPDamage = PreviewDamageAfterArmor(MinDamage.Damage, Armor, MinDamage.Pierce, Shots);
    MaxHPDamage = PreviewDamageAfterArmor(MaxDamage.Damage, Armor, MaxDamage.Pierce, Shots);
    Health = TargetUnit.GetCurrentStat(eStat_HP);
    if (AllowsShield > 0)
        Health += TargetUnit.GetCurrentStat(eStat_ShieldHP);
    // Remove dangerous weapons first when kill probabilities are comparable.
    // Do not reserve a target optimistically: the controller recomputes after
    // every actual result, so a missed kill naturally leaves a follow-up shot.
    bDirectTarget = Target.AdditionalTargets.Length == 0
        && Ability.GetMyTemplate().AbilityMultiTargetStyle == none;
    WoundFraction = 1.0 - TargetUnit.GetCurrentStat(eStat_HP) / FMax(1.0, TargetUnit.GetMaxStat(eStat_HP));
    if (DirectShots != none && DirectShots.PriceStandard(SourceUnit, Ability, TargetUnit, Target,
        Breakdown, RawChance, MinDamage, MaxDamage, AllowsShield, RawArmor))
    {
        VerifiedShot = DirectShots;
        KillChance = DirectShots.StandardKill;
    }
    else
        KillChance = EstimatedKillChance(MinHPDamage, MaxHPDamage, Health, HitChance);
    Threat = 1.0;
    if (!bDirectTarget)
        Threat = class'APX_EnemyKnowledge'.static.TargetThreat(TargetUnit);
    else if (KillChance > 0.0)
    {
        Threat = class'APX_EnemyKnowledge'.static.AttackTargetThreat(TargetUnit);
        if (DirectShots != none)
            Threat += class'APX_EnemyKnowledge'.static.SoloPressure(SourceUnit, TargetUnit);
    }

    if (VerifiedShot != none)
        Result = ScoreDamage(MinHPDamage, MaxHPDamage, Health, DirectShots.StandardHit, Threat,
            WoundFraction, true, DirectShots.StandardLoss + DirectShots.StandardShieldLoss, KillChance, bDirectTarget);
    else
    {
        Result = ScoreDamage(MinHPDamage, MaxHPDamage, Health, HitChance, Threat,
            WoundFraction, false, 0.0, 0.0, bDirectTarget);
    }
    if (VerifiedShot != none)
        Result += 2.0 * DirectShots.SurvivingShred;
    // Preserve immediate kill and shield values. Only surviving HP loss
    // can be offset by the next tick, and only beyond the existing wound.
    if (Shots == 1 && Target.AdditionalTargets.Length == 0 && TargetUnit.AffectedByEffects.Length > 0
        && Target.PrimaryTarget.ObjectID == TargetUnit.ObjectID && CivilianMargin < 0
        && (VerifiedShot == none || VerifiedShot.bCheckRecovery))
        Result = class'APX_RegenerationChoice'.static.AdjustShot(SourceUnit, Ability, TargetUnit,
            Result, MinHPDamage, MaxHPDamage, Health, HitChance, Breakdown.ResultTable[eHit_Success], RegenReview, VerifiedShot);
    if (Shots > 1)
    {
        Result += (BurstKillChance(MinHPDamage, MaxHPDamage, Health, HitChance, Shots)
            - KillChance) * 65.0 * FClamp(Threat, 0.6, 1.5);
        KillChance = BurstKillChance(MinHPDamage, MaxHPDamage, Health, HitChance, Shots);
    }
    // Multi-target actions need their own accounting so an affected linked
    // unit is not valued again as a consequence of the primary source kill.
    if (KillChance > 0.0 && Target.AdditionalTargets.Length == 0)
    {
        GetKnownSourceBenefits(SourceUnit, TargetUnit, ReleasedAllies, LinkedEnemies);
        Result += ScoreSourceBenefits(KillChance, ReleasedAllies, LinkedEnemies);
    }
    if (bNativeBindRelease && Result > -1000.0)
        Result += ScoreBindReleaseAttack(SourceUnit, TargetUnit, Ability, Target,
            Breakdown, HitChance, MinDamage, RawArmor, BindMissChance, VerifiedShot);
    // Spend free attacks before turn-ending shots and conserve scarce attacks
    // when an ordinary shot gives essentially the same outcome.
    if (Ability.GetMyTemplateName() == 'LightningHands'
        || Ability.GetMyTemplateName() == 'Whiplash')
        Result += 12.0;
    if (Ability.GetMyTemplateName() == 'CombatProtocol'
        || Ability.GetMyTemplateName() == 'HailOfBullets'
        || Ability.GetMyTemplateName() == 'Soulfire')
        Result -= 8.0;
    if (CivilianMargin >= 0 && Shots == 1 && Target.AdditionalTargets.Length == 0
        && Ability.GetMyTemplate().AbilityMultiTargetStyle == none
        && (bFinalCivilianThreat || bNearCivilian || CivilianDelay != none))
    {
        // Use the same distribution for target ranking and saving a civilian.
        // Fall back to the full-hit estimate only for an unverified preview.
        RescueKill = KillChance;
        if (VerifiedShot == none)
        {
            FullHitChance = Min(HitChance,
                Breakdown.ResultTable[eHit_Success] + Breakdown.ResultTable[eHit_Crit]);
            RescueKill = EstimatedKillChance(MinHPDamage, MaxHPDamage, Health, FullHitChance);
        }
        if (CivilianDelay != none && !bFinalCivilianThreat)
            return CivilianDelay.PriceAttack(SourceUnit, Ability, TargetUnit.ObjectID, Result, RescueKill, bNearCivilian);
        Result = class'APX_CivilianRescueKnowledge'.static.CivilianAttackScore(Result, CivilianMargin,
            RescueKill, bNearCivilian, bFinalCivilianThreat);
    }
    return Result;
}

static function bool RelayIdentityMatches(bool bSabotageMission,
    bool bNativeMissionTarget, bool bKnownArchetype)
{
    return bSabotageMission && bNativeMissionTarget && bKnownArchetype;
}

// The runtime report identified this exact official relay archetype. Two HP
// alone, a generic objective marker or an actor instance name is not evidence.
static function bool IsTransmitterRelay(XComGameState_Destructible TargetObject)
{
    local XComGameState_BattleData BattleData;
    local XComDestructibleActor Visualizer;

    if (TargetObject == none || TargetObject.bRemoved || TargetObject.Health <= 0
        || `XCOMHISTORY == none)
        return false;
    BattleData = XComGameState_BattleData(`XCOMHISTORY.GetSingleGameStateObjectForClass(
        class'XComGameState_BattleData', true));
    Visualizer = XComDestructibleActor(TargetObject.GetVisualizer());
    if (BattleData == none || Visualizer == none || Visualizer.bDeleteMe
        || Visualizer.ObjectID != TargetObject.ObjectID || Visualizer.ObjectArchetype == none)
        return false;
    return RelayIdentityMatches(BattleData.MapData.ActiveMission.sType == "SabotageTransmitter",
        class'Helpers'.static.IsObjectiveTarget(TargetObject.ObjectID),
        PathName(Visualizer.ObjectArchetype)
            ~= "DestroyTransmitter_TempAssets.Archetypes.ARC_IA_PsionicNode");
}

// Stock MissionDefs identifies PlantBomb as this mission's strategy objective,
// while Sweep is separate. Do not invent remaining turns or keep a relay bonus
// after X4 is planted merely because there are still enemies to sweep.
static function bool HasUnfinishedTransmitterPlantObjective()
{
    local XComGameState_BattleData BattleData;
    local int Index;

    if (`XCOMHISTORY == none)
        return false;
    BattleData = XComGameState_BattleData(`XCOMHISTORY.GetSingleGameStateObjectForClass(
        class'XComGameState_BattleData', true));
    if (BattleData == none || BattleData.MapData.ActiveMission.sType != "SabotageTransmitter")
        return false;
    for (Index = 0; Index < Min(32, BattleData.MapData.ActiveMission.MissionObjectives.Length); ++Index)
    {
        if (BattleData.MapData.ActiveMission.MissionObjectives[Index].ObjectiveName == 'PlantBomb')
            return BattleData.MapData.ActiveMission.MissionObjectives[Index].bIsStrategyObjective
                && !BattleData.MapData.ActiveMission.MissionObjectives[Index].bCompleted;
    }
    return false;
}

static function bool RelayEventBudgetAllowed(int Damaged, int Destroyed, int Annihilated)
{
    return Damaged >= 0 && Damaged <= 32 && Destroyed >= 0 && Destroyed <= 32
        && Annihilated >= 0 && Annihilated <= 32 && Damaged + Destroyed + Annihilated <= 32;
}

// A surviving hit can trigger DamagedEvents, while a pristine lethal hit can
// use AnnihilatedEvents instead of DestroyedEvents. Cover all three within one
// budget; no secondary-explosion solver or blast-volume enumeration is added.
static function bool RelayHasNoRadialEvent(XComGameState_Destructible TargetObject)
{
    local XComDestructibleActor Visualizer;
    local int Index;

    Visualizer = XComDestructibleActor(TargetObject.GetVisualizer());
    if (Visualizer == none || Visualizer.bDeleteMe
        || Visualizer.ObjectID != TargetObject.ObjectID
        || !RelayEventBudgetAllowed(Visualizer.DamagedEvents.Length,
            Visualizer.DestroyedEvents.Length, Visualizer.AnnihilatedEvents.Length))
        return false;
    for (Index = 0; Index < Visualizer.DamagedEvents.Length; ++Index)
    {
        if (XComDestructibleActor_Action_RadialDamage(Visualizer.DamagedEvents[Index].Action) != none)
            return false;
    }
    for (Index = 0; Index < Visualizer.DestroyedEvents.Length; ++Index)
    {
        if (XComDestructibleActor_Action_RadialDamage(Visualizer.DestroyedEvents[Index].Action) != none)
            return false;
    }
    for (Index = 0; Index < Visualizer.AnnihilatedEvents.Length; ++Index)
    {
        if (XComDestructibleActor_Action_RadialDamage(Visualizer.AnnihilatedEvents[Index].Action) != none)
            return false;
    }
    return true;
}

// A destruction opportunity buys objective time, not a guessed number of
// points/turns. The bounded bonus prefers an actual likely destruction and
// stays below ready PlantBomb (200), stabilization (400) and emergency healing.
static function float ScoreRelayOpportunity(float MinDamage, float MaxDamage,
    float Health, int HitChance, float MoveRisk)
{
    local float Chance, ExpectedDamage, Value;

    if (Health <= 0.0 || MaxDamage <= 0.0 || HitChance <= 0 || MaxDamage < MinDamage)
        return -10000.0;
    Chance = float(Clamp(HitChance, 0, 100)) / 100.0;
    ExpectedDamage = FMax(0.0, (MinDamage + MaxDamage) * 0.5) * Chance;
    Value = FMin(35.0, ExpectedDamage * 5.0);
    if (MaxDamage >= Health)
        Value += 50.0 * Chance;
    if (MinDamage >= Health)
        Value += 60.0 * Chance;
    return FMin(135.0, Value) - FMax(0.0, MoveRisk);
}

/** Rank a native, visible hostile objective. AttackTile starts at the source.
 * Only the verified relay and stock MP punch can replace it with a safe path endpoint.
 */
static function float ScoreObjectiveAttack(XComGameState_Unit SourceUnit,
    XComGameState_Ability Ability, AvailableTarget Target,
    array<StateObjectReference> VisibleEnemies, out TTile AttackTile)
{
    local XComGameState_Destructible Destructible;
    local X2AbilityTemplate AbilityTemplate;
    local ShotBreakdown Breakdown;
    local WeaponDamageValue MinDamage, MaxDamage;
    local int HitChance, AllowsShield;
    local float ExpectedDamage, Result, MeleePenalty;
    local bool bRelay, bMovingMelee;

    if (SourceUnit == none || Ability == none || `XCOMHISTORY == none
        || Ability.OwnerStateObject.ObjectID != SourceUnit.ObjectID)
        return -10000.0;
    AbilityTemplate = Ability.GetMyTemplate();
    if (AbilityTemplate == none || Target.AdditionalTargets.Length != 0
        || AbilityTemplate.AbilityTargetStyle == none
        || !AbilityTemplate.AbilityTargetStyle.IsA('X2AbilityTarget_Single')
        || AbilityTemplate.AbilityMultiTargetStyle != none
        || AbilityTemplate.AbilityToHitCalc == none)
        return -10000.0;
    Destructible = XComGameState_Destructible(`XCOMHISTORY.GetGameStateForObjectID(Target.PrimaryTarget.ObjectID));
    if (Destructible == none || Destructible.bRemoved || Destructible.Health <= 0
        || !Destructible.IsTargetable(SourceUnit.GetTeam())
        || !SourceUnit.TargetIsEnemy(Destructible.ObjectID)
        || !class'Helpers'.static.IsObjectiveTarget(Destructible.ObjectID)
        || !class'X2TacticalVisibilityHelpers'.static.CanXComSquadSeeTarget(Destructible.ObjectID))
        return -10000.0;

    bRelay = IsTransmitterRelay(Destructible);
    if (bRelay && (!HasUnfinishedTransmitterPlantObjective() || !RelayHasNoRadialEvent(Destructible)))
        return -10000.0;
    bMovingMelee = AbilityTemplate.AbilityTargetStyle.IsA('X2AbilityTarget_MovingMelee');
    if (bMovingMelee)
    {
        // Only the MP punch has verified non-unit targeting and no knockback.
        if (!bRelay || Ability.GetMyTemplateName() != 'DevastatingPunchMP'
            || AbilityTemplate.TargetingMethod == none
            || !AbilityTemplate.TargetingMethod.default.ProvidesPath
            || !HasRequiredMeleePath(SourceUnit, Destructible, AbilityTemplate,
                VisibleEnemies, MeleePenalty, AttackTile))
            return -10000.0;
    }
    else if (AbilityTemplate.TargetingMethod != none
        && AbilityTemplate.TargetingMethod.default.ProvidesPath)
        return -10000.0;

    HitChance = Clamp(Ability.GetShotBreakdown(Target, Breakdown), 0, 100);
    if (HitChance < default.MinimumHitChance)
        return -10000.0;
    Ability.GetDamagePreview(Target.PrimaryTarget, MinDamage, MaxDamage, AllowsShield);
    if (bRelay)
        return ScoreRelayOpportunity(MinDamage.Damage, MaxDamage.Damage,
            Destructible.Health, HitChance, MeleePenalty);
    ExpectedDamage = float(MinDamage.Damage + MaxDamage.Damage) * 0.5 * float(HitChance) / 100.0;
    if (ExpectedDamage <= 0.0)
        return -10000.0;
    Result = 160.0 + ExpectedDamage * 8.0;
    if (MinDamage.Damage >= Destructible.Health)
        Result += 25.0 * float(HitChance) / 100.0;
    return Result;
}

// Bleeding is a distinct rescue state. Unconscious/stabilized soldiers need
// revival or evacuation instead; dead bodies must never become healing goals.
// Do not require IsAbleToAct/!IsIncapacitated on the patient being rescued.
static function bool IsRescuePatient(XComGameState_Unit SourceUnit,
    XComGameState_Unit TargetUnit)
{
    return SourceUnit != none && TargetUnit != none
        && SourceUnit.ObjectID != TargetUnit.ObjectID
        && SourceUnit.GetAssociatedPlayerID() == TargetUnit.GetAssociatedPlayerID()
        && SourceUnit.GetTeam() == eTeam_XCom && TargetUnit.GetTeam() == eTeam_XCom
        && SourceUnit.IsFriendlyUnit(TargetUnit)
        && !TargetUnit.bRemoved && !TargetUnit.bRemovedFromPlay
        && TargetUnit.GetMyTemplate() != none && !TargetUnit.GetMyTemplate().bIsCosmetic
        && TargetUnit.IsBleedingOut() && !TargetUnit.IsBeingCarried();
}

// CanActivateAbility checks the real shooter, cooldown, ammo/charges and AP,
// independently of whether a target currently lies in the medikit's range.
// This lets navigation propose a rescue without inventing an extra medikit.
static function XComGameState_Ability GetReadyStabilizeAbility(
    XComGameState_Unit SourceUnit, XComGameState_Unit TargetUnit)
{
    local StateObjectReference AbilityRef;
    local XComGameState_Ability Ability;
    local X2AbilityTemplate Template;

    if (!IsRescuePatient(SourceUnit, TargetUnit) || !SourceUnit.IsAbleToAct())
        return none;
    foreach SourceUnit.Abilities(AbilityRef)
    {
        Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(AbilityRef.ObjectID));
        if (Ability == none || Ability.OwnerStateObject.ObjectID != SourceUnit.ObjectID
            || default.StabilizeAbilities.Find(Ability.GetMyTemplateName()) == INDEX_NONE
            || !Ability.IsAbilityInputTriggered() || Ability.IsAbilityFreeAiming())
            continue;
        Template = Ability.GetMyTemplate();
        // Only the configured single-target stabilization contract is known.
        // Radius/revival abilities need an explicit planner of their own.
        if (Template == none || Template.Hostility != eHostility_Defensive
            || Template.AbilityTargetStyle == none
            || Template.AbilityTargetStyle.Class != class'X2AbilityTarget_Single'
            || Template.AbilityMultiTargetStyle != none)
            continue;
        if (Ability.CanActivateAbility(SourceUnit) == 'AA_Success'
            && Template.CheckTargetConditions(Ability, SourceUnit, TargetUnit) == 'AA_Success')
            return Ability;
    }
    return none;
}

// A position proposal, not an activation. The next decision still needs the
// native available-target cache to authorize the actual stabilization order.
static function bool CanStabilizeFromTile(XComGameState_Unit SourceUnit,
    XComGameState_Unit TargetUnit, XComGameState_Ability Ability, TTile Tile)
{
    local X2AbilityTemplate Template;
    local vector SourceLocation, TargetLocation;
    local float HitRange;

    if (!IsRescuePatient(SourceUnit, TargetUnit) || Ability == none
        || Ability.OwnerStateObject.ObjectID != SourceUnit.ObjectID)
        return false;
    Template = Ability.GetMyTemplate();
    if (Template == none || Template.AbilityTargetStyle == none
        || Template.AbilityTargetStyle.Class != class'X2AbilityTarget_Single'
        || Template.AbilityMultiTargetStyle != none
        || default.StabilizeAbilities.Find(Ability.GetMyTemplateName()) == INDEX_NONE)
        return false;
    HitRange = Template.AbilityTargetStyle.GetHitRange(Ability);
    if (HitRange < 0.0)
        return true;
    SourceLocation = `XWORLD.GetPositionFromTileCoordinates(Tile);
    TargetLocation = `XWORLD.GetPositionFromTileCoordinates(TargetUnit.TileLocation);
    return VSizeSq(SourceLocation - TargetLocation) <= Square(HitRange);
}

static function float ScoreMedical(XComGameState_Unit SourceUnit,
    XComGameState_Unit TargetUnit, bool bStabilize)
{
    local float Health, MaxHealth, MissingHealth;

    if (SourceUnit == none || TargetUnit == none)
        return -10000.0;
    if (TargetUnit.bRemoved || TargetUnit.bRemovedFromPlay || !SourceUnit.IsFriendlyUnit(TargetUnit))
        return -10000.0;
    if (bStabilize)
    {
        if (TargetUnit.IsBleedingOut())
            return 400.0;
        return -10000.0;
    }
    if (!TargetUnit.IsAlive() || TargetUnit.IsBleedingOut())
        return -10000.0;

    Health = TargetUnit.GetCurrentStat(eStat_HP);
    MaxHealth = FMax(1.0, TargetUnit.GetMaxStat(eStat_HP));
    MissingHealth = MaxHealth - Health;
    if (MissingHealth <= 0.0)
        return -10000.0;
    if (Health / MaxHealth <= default.EmergencyHealthFraction)
        return 140.0 + MissingHealth * 4.0;
    return 20.0 + MissingHealth * 4.0;
}

static function int FindSelfTarget(AvailableAction Action, int UnitID)
{
    local int Index;
    for (Index = 0; Index < Action.AvailableTargets.Length; ++Index)
    {
        if (Action.AvailableTargets[Index].PrimaryTarget.ObjectID == UnitID)
            return Index;
    }
    return INDEX_NONE;
}

/**
 * Veto a speculative native Overwatch while a currently visible opponent is
 * provably an originally owned, reclaimable squadmate under foreign control.
 * The engine chooses future reaction targets; we cannot remove a specific
 * target from its native trigger list or predict future mind control.
 * @param bReclaimableVisible Verified CURRENT target, not future speculation.
 * @return Negative disabled score on risk to an ally; else original utility.
 */
static function float GuardOverwatchForKnownAlly(float Score,
    bool bReclaimableVisible)
{
    if (bReclaimableVisible)
        return -10000.0;
    return Score;
}

/**
 * Scan at most 64 current squad-visible hostile references for an actually
 * reclaimable controlled ally. Does not read hidden enemies, AI intentions
 * or a possible future control action, and has no gameplay state effects.
 */
static function bool HasVisibleReclaimableReactionTarget(
    XComGameState_Unit UnitState,
    const out array<StateObjectReference> VisibleEnemies)
{
    local StateObjectReference EnemyRef;
    local XComGameState_Unit Enemy;

    if (UnitState == none || `XCOMHISTORY == none
        || VisibleEnemies.Length > 64)
        return true; // Unknown/overflow: fail closed on speculative OW.
    foreach VisibleEnemies(EnemyRef)
    {
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(
            EnemyRef.ObjectID));
        if (Enemy != none
            && IsVisibleHostile(UnitState, Enemy, VisibleEnemies)
            && IsReclaimableControlledSquadmate(UnitState, Enemy))
            return true;
    }
    return false;
}

/**
 * Resolve the stock movement reaction granted to this soldier for the arming
 * ability's actual weapon. Missing or unsupported pairs yield no evidence.
 */
static function XComGameState_Ability ResolveStockReactionShot(
    XComGameState_Unit Soldier, XComGameState_Ability ArmAbility)
{
    local name ShotName;
    local StateObjectReference ShotRef;
    local XComGameState_Ability Shot;

    if (Soldier == none || ArmAbility == none || `XCOMHISTORY == none
        || ArmAbility.OwnerStateObject.ObjectID != Soldier.ObjectID
        || ArmAbility.SourceWeapon.ObjectID <= 0)
        return none;
    switch (ArmAbility.GetMyTemplateName())
    {
    case 'Overwatch':
    case 'SniperRifleOverwatch':
        ShotName = 'OverwatchShot';
        break;
    case 'PistolOverwatch':
        ShotName = 'PistolOverwatchShot';
        break;
    case 'LongWatch':
        ShotName = 'LongWatchShot';
        break;
    default:
        return none;
    }
    ShotRef = Soldier.FindAbility(ShotName, ArmAbility.SourceWeapon);
    if (ShotRef.ObjectID <= 0)
        return none;
    Shot = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(ShotRef.ObjectID));
    if (Shot == none || Shot.OwnerStateObject.ObjectID != Soldier.ObjectID)
        return none;
    return Shot;
}

/** Evaluate current range and target conditions of the resolved stock reaction.
 * The caller supplies the shot's template and a living squad-visible enemy.
 */
static function bool IsCurrentReactionTarget(X2AbilityTemplate Template,
    XComGameState_Ability Shot, XComGameState_Unit Soldier, XComGameState_Unit Enemy)
{
    return Template.AbilityTargetStyle.ValidatePrimaryTargetOption(Shot, Soldier, Enemy)
        && Template.CheckTargetConditions(Shot, Soldier, Enemy) == 'AA_Success';
}

/**
 * Test the target half of the movement listener on up to 64 current contacts.
 * The reaction's own style checks weapon range, and its conditions evaluate
 * visibility (including Long Watch squadsight) and target exclusions at the
 * present tile. Future movement, concealment breaks and hits remain unknown.
 */
static function bool HasPlausibleLocalReactionLane(XComGameState_Unit Soldier,
    XComGameState_Ability ArmAbility, const out array<StateObjectReference> SquadVisibleEnemies)
{
    local XComGameState_Ability Shot;
    local X2AbilityTemplate Template;
    local XComGameState_Unit Enemy;
    local StateObjectReference Ref;

    if (SquadVisibleEnemies.Length == 0 || SquadVisibleEnemies.Length > 64)
        return false;
    Shot = ResolveStockReactionShot(Soldier, ArmAbility);
    if (Shot == none)
        return false;
    Template = Shot.GetMyTemplate();
    if (Template == none || Template.AbilityTargetStyle == none
        || Template.AbilityTargetStyle.Class != class'X2AbilityTarget_Single')
        return false;

    foreach SquadVisibleEnemies(Ref)
    {
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
        if (IsVisibleHostile(Soldier, Enemy, SquadVisibleEnemies)
            && IsCurrentReactionTarget(Template, Shot, Soldier, Enemy))
            return true;
    }
    return false;
}

/** Mark an injured searcher with very little absolute or relative HP. */
static function bool IsFragileSearcher(float Health, float Maximum)
{
    return Health > 0.0 && Maximum > Health
        && (Health <= 2.0 || Health < 0.35 * Maximum);
}

/** Revalue a legal reload of the primary's last round during contact loss.
 * Require a verified cost and a remaining ordinary AP for a response.
 * Unknown costs, other slots and a full one-shot weapon retain the old score.
 */
private static function float SearchReloadValue(XComGameState_Unit Soldier,
    XComGameState_Ability Ability, XComGameState_Item Weapon, float LegacyScore)
{
    local int PointCost, RetainedTotal, RetainedStandard;

    if (Weapon.Ammo != 1 || Weapon.GetClipSize() <= 1
        || Soldier.GetItemInSlot(eInvSlot_PrimaryWeapon) != Weapon
        || !IsFragileSearcher(Soldier.GetCurrentStat(eStat_HP), Soldier.GetMaxStat(eStat_HP)))
        return LegacyScore;
    PointCost = ReadReloadPointCost(Soldier, Ability, Weapon, RetainedTotal, RetainedStandard);
    if (RetainedStandard < 1)
        return LegacyScore;
    if (PointCost == 0)
        return FMax(21.0, LegacyScore);
    if (PointCost == 1)
        return FMax(12.0, LegacyScore);
    return LegacyScore;
}

/** Score self-targeted actions and veto Overwatch before choosing this unit's best alternative. */
static function float ScoreSelfAction(XComGameState_Unit UnitState,
    XComGameState_Ability Ability, name AbilityName,
    array<StateObjectReference> VisibleEnemies, bool bSquadOverwatchSafe,
    optional bool bRecentContact, optional bool bRoutineReloadPolicy,
    optional out int iConditionalPaidReload, optional int ContactHistoryIndex,
    optional APX_MissionRecorder HunkerRecorder)
{
    local XComGameState_Item Weapon;
    local APX_HunkerDefense Guard;
    local bool bBurning, bConcealed;
    local float HunkerScore;
    local int RangedThreats, NearbyMelee, ClipSize, PointCost, RetainedTotal, RetainedStandard;
    local float RangedRisk, HealthFraction, ReloadScore, ReserveScore;

    iConditionalPaidReload = 0;
    if (default.ReloadAbilities.Find(AbilityName) != INDEX_NONE)
    {
        Weapon = XComGameState_Item(`XCOMHISTORY.GetGameStateForObjectID(Ability.SourceWeapon.ObjectID));
        if (Weapon == none)
            Weapon = UnitState.GetItemInSlot(eInvSlot_PrimaryWeapon);
        if (Weapon == none)
            return -10000.0;
        ClipSize = Weapon.GetClipSize();
        if (Weapon.Ammo >= ClipSize)
            return -10000.0;
        if (Weapon.Ammo == 0)
            ReloadScore = ScoreEmptyReload(VisibleEnemies.Length > 0, bRecentContact);
        else
            ReloadScore = ScorePartialReload(VisibleEnemies.Length > 0, bRecentContact);
        if (bRecentContact && VisibleEnemies.Length == 0 && Weapon.Ammo == 1)
            return SearchReloadValue(UnitState, Ability, Weapon, ReloadScore);
        if (!bRoutineReloadPolicy || bRecentContact || VisibleEnemies.Length > 0)
            return ReloadScore;
        PointCost = ReadReloadPointCost(UnitState, Ability, Weapon, RetainedTotal, RetainedStandard);
        ReserveScore = ScoreReloadReserve(Weapon.Ammo, ClipSize, PointCost, RetainedTotal,
            RetainedStandard, UnitState.NumActionPoints('standard'), ReloadScore);
        if (IsConditionalPaidPartialReload(Weapon.Ammo, PointCost,
            UnitState.NumActionPoints('standard'), ReloadScore, ReserveScore))
            iConditionalPaidReload = 1;
        return ReserveScore;
    }
    if (default.OverwatchAbilities.Find(AbilityName) == INDEX_NONE
        && default.HunkerAbilities.Find(AbilityName) == INDEX_NONE)
        return -10000.0;

    if (default.OverwatchAbilities.Find(AbilityName) == INDEX_NONE)
    {
        Guard = new class'APX_HunkerDefense';
        if (!Guard.Begin(UnitState, Ability, ContactHistoryIndex, VisibleEnemies.Length, HunkerRecorder != none))
            return -10000.0;
    }
    RangedRisk = DefensiveRisk(UnitState, VisibleEnemies, RangedThreats, NearbyMelee, Guard);
    HealthFraction = UnitState.GetCurrentStat(eStat_HP)
        / FMax(1.0, UnitState.GetMaxStat(eStat_HP));
    if (default.OverwatchAbilities.Find(AbilityName) != INDEX_NONE)
        return GuardOverwatchForKnownAlly(
            ScoreOverwatchDefense(
                HasPlausibleLocalReactionLane(UnitState, Ability, VisibleEnemies),
                UnitState.IsConcealed(), HealthFraction, RangedRisk, NearbyMelee,
                VisibleEnemies.Length > 0 || bRecentContact),
            !bSquadOverwatchSafe);
    if (!Guard.Current(UnitState, Ability))
        return -10000.0;
    bBurning = UnitState.IsBurning();
    bConcealed = UnitState.IsConcealed();
    HunkerScore = ScoreHunkerDefense(HealthFraction, RangedRisk, RangedThreats,
        NearbyMelee, bBurning, bConcealed);
    if (HunkerRecorder != none)
        HunkerRecorder.QueueRoutineOverwatchMarker("hunker_offer", Guard.Describe(UnitState, Ability,
            HealthFraction, RangedRisk, NearbyMelee, bBurning, bConcealed, HunkerScore));
    return HunkerScore;
}

/**
 * Native Reload_BuildGameState can bypass ApplyCost through a weapon-upgrade
 * callback. The stock FreeReloadCost callback spends a UnitValue on success;
 * never call it during planning. Any unresolved upgrade or callback is unknown.
 * Under the supported stock Reload builder, an ordinary weapon without
 * such a callback permits an AP projection.
 */
private static function bool ReloadCostHasNoUpgradeOverride(XComGameState_Item Weapon)
{
    local array<name> UpgradeNames;
    local array<X2WeaponUpgradeTemplate> Upgrades;
    local int Index;

    if (Weapon == none)
        return false;
    UpgradeNames = Weapon.GetMyWeaponUpgradeTemplateNames();
    if (UpgradeNames.Length > 32)
        return false;
    Upgrades = Weapon.GetMyWeaponUpgradeTemplates();
    if (Upgrades.Length != UpgradeNames.Length)
        return false;
    for (Index = 0; Index < Upgrades.Length; ++Index)
    {
        if (Upgrades[Index] == none || Upgrades[Index].DataName != UpgradeNames[Index]
            || Upgrades[Index].FreeReloadCostFn != none)
            return false;
    }
    return true;
}

/** Confirm the actual owned source of the supported native reload.
 * The legacy primary-slot fallback does not establish a verifiable AP cost.
 */
private static function bool IsOwnedReloadSource(XComGameState_Unit UnitState,
    XComGameState_Ability Ability, XComGameState_Item Weapon)
{
    return UnitState != none && Ability != none && Weapon != none && `TACTICALRULES != none
        && UnitState.GetAssociatedPlayerID() > 0
        && UnitState.GetAssociatedPlayerID() == `TACTICALRULES.GetLocalClientPlayerObjectID()
        && UnitState.GetTeam() == eTeam_XCom
        && Ability.OwnerStateObject.ObjectID == UnitState.ObjectID
        && Ability.GetMyTemplateName() == 'Reload'
        && Ability.SourceWeapon.ObjectID == Weapon.ObjectID && Weapon.ObjectID > 0
        && !Weapon.bRemoved && Weapon.OwnerStateObject.ObjectID == UnitState.ObjectID
        && X2WeaponTemplate(Weapon.GetMyTemplate()) != none;
}

/**
 * Project the supported stock Reload builder's own typed AP cost, not the enemy's.
 * This is a stock-implementation contract, not proof of arbitrary modded
 * builders under the same template name. Only zero/one exact nonmovement
 * AP cost and a verified source are modeled.
 * ProjectAfterAction copies typed points and respects free/consume-all/native
 * point cost. Unknown costs do not participate in reserve prioritization.
 */
static function int ReadReloadPointCost(XComGameState_Unit UnitState,
    XComGameState_Ability Ability, XComGameState_Item Weapon,
    out int RetainedTotal, out int RetainedStandard)
{
    local X2AbilityTemplate Template;
    local X2AbilityCost_ActionPoints APCost;
    local array<name> SeenTypes, RemainingPoints;
    local name PointType;
    local int Cost;

    RetainedTotal = -1;
    RetainedStandard = -1;
    if (!IsOwnedReloadSource(UnitState, Ability, Weapon) || UnitState.ActionPoints.Length > 16)
        return -1;
    Template = Ability.GetMyTemplate();
    if (Template == none || Template.BuildNewGameStateFn == none
        || Template.AbilityCosts.Length > 1 || !ReloadCostHasNoUpgradeOverride(Weapon))
        return -1;
    if (Template.AbilityCosts.Length == 1)
    {
        APCost = X2AbilityCost_ActionPoints(Template.AbilityCosts[0]);
        if (APCost == none || APCost.Class != class'X2AbilityCost_ActionPoints'
            || APCost.bMoveCost || APCost.bAddWeaponTypicalCost
            || APCost.iNumPoints < 0 || APCost.AllowedTypes.Length > 16)
            return -1;
        foreach APCost.AllowedTypes(PointType)
        {
            if (SeenTypes.Find(PointType) != INDEX_NONE)
                return -1;
            SeenTypes.AddItem(PointType);
        }
    }
    if (!class'APX_ActionEconomy'.static.ProjectAfterAction(Ability, UnitState, RemainingPoints))
        return -1;
    Cost = UnitState.ActionPoints.Length - RemainingPoints.Length;
    if (Cost < 0)
        return -1;
    RetainedTotal = RemainingPoints.Length;
    RetainedStandard = 0;
    foreach RemainingPoints(PointType)
    {
        if (PointType == 'standard')
            ++RetainedStandard;
    }
    return Cost;
}

/** Validate a single stationary point cost before a lethal-area comparison.
 * The native Quickdraw callback reads the source slot. A weapon surcharge
 * also requires an owned source with a valid template. Do not evaluate
 * unknown cost subclasses or speculative free-fire and refund effects.
 */
static function bool SupportsExitOrderCost(XComGameState_Unit Soldier, XComGameState_Ability Ability)
{
    local X2AbilityTemplate Template;
    local XComGameState_Item Item;
    local X2WeaponTemplate Weapon;
    local X2AbilityCost Cost;
    local X2AbilityCost_ActionPoints Points;
    local array<name> Seen;
    local name Kind;
    local int PointCosts;

    if (Soldier == none || Ability == none || Ability.bRemoved
        || Ability.OwnerStateObject.ObjectID != Soldier.ObjectID || Soldier.ActionPoints.Length > 16)
        return false;
    Template = Ability.GetMyTemplate();
    if (Template == none || Template.AbilityCosts.Length > 8 || Template.BuildNewGameStateFn == none
        || (Template.TargetingMethod != none && Template.TargetingMethod.default.ProvidesPath)
        || X2AbilityTarget_MovingMelee(Template.AbilityTargetStyle) != none)
        return false;
    if (Ability.GetMyTemplateName() == 'Reload')
    {
        Item = Ability.GetSourceWeapon();
        if (!IsOwnedReloadSource(Soldier, Ability, Item) || !ReloadCostHasNoUpgradeOverride(Item))
            return false;
    }
    foreach Template.AbilityCosts(Cost)
    {
        if (Cost == none)
            return false;
        if (Cost.Class == class'X2AbilityCost_Ammo' || Cost.Class == class'X2AbilityCost_Charges')
            continue;
        Points = X2AbilityCost_ActionPoints(Cost);
        if (Points == none || PointCosts > 0 || Points.bMoveCost
            || (Points.Class != class'X2AbilityCost_ActionPoints'
                && Points.Class != class'X2AbilityCost_QuickdrawActionPoints')
            || Points.iNumPoints < 0 || Points.AllowedTypes.Length == 0 || Points.AllowedTypes.Length > 16)
            return false;
        foreach Points.AllowedTypes(Kind)
        {
            if (Seen.Find(Kind) != INDEX_NONE)
                return false;
            Seen.AddItem(Kind);
        }
        if (Points.bAddWeaponTypicalCost || Points.Class == class'X2AbilityCost_QuickdrawActionPoints')
        {
            Item = Ability.GetSourceWeapon();
            if (Item == none || Item.bRemoved || Item.ObjectID <= 0 || Item.ObjectID != Ability.SourceWeapon.ObjectID
                || Item.OwnerStateObject.ObjectID != Soldier.ObjectID)
                return false;
            Weapon = X2WeaponTemplate(Item.GetMyTemplate());
            if (Weapon == none || (Points.bAddWeaponTypicalCost && Weapon.iTypicalActionCost < 0))
                return false;
        }
        ++PointCosts;
    }
    return PointCosts == 1;
}

/** Count only typed points usable by this soldier's actual StandardMove.
 * Return -1 for an unsupported forecast. Zero means the proposed action
 * spends the last usable movement point, including consume-all costs.
 */
static function int MovePointsAfterExitOrder(XComGameState_Unit Soldier,
    XComGameState_Ability Ability, X2AbilityCost_ActionPoints MoveCost)
{
    local array<name> Remaining;
    local name Kind;
    local int Usable;

    if (!SupportsExitOrderCost(Soldier, Ability) || MoveCost == none
        || !class'APX_ActionEconomy'.static.ProjectAfterAction(Ability, Soldier, Remaining, false, true))
        return -1;
    foreach Remaining(Kind)
    {
        if (MoveCost.AllowedTypes.Find(Kind) != INDEX_NONE)
            ++Usable;
    }
    return Usable;
}

/** Freeze the actual selected reload's pre-submission reserve and supported
 * AP projection in its existing action record. -1 is unavailable, not zero.
 * No upgrade free-reload callback or native ability activation is performed.
 */
static function string DescribeReloadReserve(XComGameState_Unit UnitState,
    XComGameState_Ability Ability)
{
    local XComGameState_Item Weapon;
    local int Ammo, ClipSize, PointCost, RetainedTotal, RetainedStandard;

    if (Ability == none || Ability.GetMyTemplateName() != 'Reload')
        return "";
    Ammo = -1;
    ClipSize = -1;
    PointCost = -1;
    RetainedTotal = -1;
    RetainedStandard = -1;
    if (`XCOMHISTORY != none && Ability.SourceWeapon.ObjectID > 0)
    {
        Weapon = XComGameState_Item(`XCOMHISTORY.GetGameStateForObjectID(Ability.SourceWeapon.ObjectID));
        if (IsOwnedReloadSource(UnitState, Ability, Weapon))
        {
            Ammo = Max(-1, Weapon.Ammo);
            ClipSize = Max(-1, Weapon.GetClipSize());
            PointCost = ReadReloadPointCost(UnitState, Ability, Weapon, RetainedTotal, RetainedStandard);
        }
    }
    return "|reload_ammo=" $ Ammo $ "|reload_clip=" $ ClipSize $ "|reload_ap_cost=" $ PointCost
        $ "|reload_retained_total=" $ RetainedTotal $ "|reload_retained_standard=" $ RetainedStandard;
}

/**
 * In peaceful routine travel, fill genuinely low stock before an ordinary
 * route (capped at 80), if a one-point reload leaves a standard AP.
 * Without a qualified own ordinary blue, this deliberately trades travel
 * for reserve. #166 makes only the paid partial premium conditional on the
 * existing own movement result in the controller. One remaining AP without
 * a genuine first-blue ticket cannot authorize routine movement. A zero-AP
 * projection under the supported builder does not spend a standard point.
 * Paid last-AP reloads and other non-priority or unknown costs keep their
 * legacy score in the ordinary competition. Qualified routine second-blue
 * moves already outrank a partial reload at 12; no speculative deferral.
 */
static function float ScoreReloadReserve(int Ammo, int ClipSize, int PointCost,
    int RetainedTotal, int RetainedStandard, int StandardBefore, float LegacyScore)
{
    if (ClipSize <= 0 || Ammo < 0 || Ammo >= ClipSize)
        return -10000.0;
    if (PointCost < 0 || RetainedTotal < 0 || RetainedStandard < 0)
        return LegacyScore;
    if (PointCost == 0)
        return FMax(LegacyScore, 81.0);
    if (Ammo <= Max(1, ClipSize / 3) && PointCost == 1
        && StandardBefore >= 2 && RetainedStandard > 0)
        return FMax(LegacyScore, 81.0);
    return LegacyScore;
}

/** Only a supported positive paid partial premium with exactly two standard
 * AP is conditional. The existing reserve scorer establishes low stock,
 * retained standard AP and known cost before this check. Empty and free
 * reloads keep their premium, unknown cost never receives it.
 */
static function bool IsConditionalPaidPartialReload(int Ammo, int PointCost,
    int StandardBefore, float LegacyScore, float ReserveScore)
{
    return Ammo > 0 && PointCost == 1 && StandardBefore == 2 && ReserveScore > LegacyScore;
}

/** Legacy partial-reload context value, also the unknown-cost fallback. */
static function float ScorePartialReload(bool bVisibleEnemy, bool bRecentContact)
{
    if (bRecentContact)
        return 1.0;
    if (bVisibleEnemy)
        return 3.0;
    return 12.0;
}

static function float ScoreEmptyReload(bool bVisibleEnemy, bool bRecentContact)
{
    if (bVisibleEnemy || bRecentContact)
        return 35.0;
    return 18.0;
}

/** Keep the shared directional risk and nearby melee cost. Only Hunker
 * supplies a guard to deduplicate contacts and filter the ranged benefit.
 */
static function float DefensiveRisk(XComGameState_Unit UnitState,
    array<StateObjectReference> VisibleEnemies, out int RangedThreats, out int NearbyMelee,
    optional APX_HunkerDefense Guard)
{
    local XComGameState_Unit Enemy;
    local StateObjectReference EnemyRef;
    local array<int> Seen;
    local float Distance, Risk, TotalRisk, WorstRisk;

    RangedThreats = 0;
    NearbyMelee = 0;
    if (Guard != none && Guard.bLimited)
        return 0.0;
    foreach VisibleEnemies(EnemyRef)
    {
        if (Guard != none)
        {
            if (Seen.Find(EnemyRef.ObjectID) != INDEX_NONE)
                continue;
            Seen.AddItem(EnemyRef.ObjectID);
        }
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(EnemyRef.ObjectID));
        if (!IsVisibleHostile(UnitState, Enemy, VisibleEnemies))
            continue;
        Distance = class'APX_MissionPlanner'.static.TileDistance(UnitState.TileLocation, Enemy.TileLocation);
        if (Enemy.IsMeleeOnly())
        {
            if (Distance <= 8.0)
                ++NearbyMelee;
            continue;
        }
        // The same obstruction discount as movement: otherwise Aid Protocol
        // can displace an escape by valuing an obstructed shot as fully open.
        Risk = class'APX_MissionPlanner'.static.ThreatRiskAtTile(
            UnitState, Enemy, UnitState.TileLocation);
        if (Guard != none && !Guard.Counts(UnitState, Enemy, Risk))
            continue;
        ++RangedThreats;
        TotalRisk += Risk;
        WorstRisk = FMax(WorstRisk, Risk);
    }
    return class'APX_MissionPlanner'.static.CombinedExposure(TotalRisk, WorstRisk, 1.0);
}

/** Rank the reserve against legal alternatives. Only a target that passes the
 * soldier's reaction checks merits the higher close-contact scores. Squad-only
 * or remembered contact retains a low fallback score.
 */
static function float ScoreOverwatchDefense(bool bReactionLane, bool bConcealed,
    float HealthFraction, float RangedRisk, int NearbyMelee,
    optional bool bSquadOnlyContact)
{
    local float Result;

    if (!bReactionLane)
    {
        if (bSquadOnlyContact)
            return 5.0;
        return 2.0;
    }
    Result = 17.0;
    if (bConcealed)
        Result = 22.0;
    Result -= FMin(7.0, RangedRisk * 0.12) * (1.0 - FClamp(HealthFraction, 0.0, 1.0));
    // A nearby melee attacker is likely to move; an available reaction can be
    // preferable to hunkering, while a legal immediate kill still scores higher.
    if (NearbyMelee > 0)
        Result += 5.0;
    return Result;
}

/**
 * Rank a legal Hunker Down against other actions at the soldier's current tile.
 * RangedRisk includes only sources with a roll sensitive to an installed bonus,
 * using the shared directional exposure estimate before the HP multiplier.
 * Scale the benefit of guarding a wounded soldier by that exposure. A single
 * unweighted, unobstructed ranged threat against an uncovered tile rates 42
 * (30 directional risk passed to CombinedExposure as both sum and maximum).
 */
static function float ScoreHunkerDefense(float HealthFraction, float RangedRisk,
    int RangedThreats, int NearbyMelee, bool bBurning, bool bConcealed)
{
    local float Result, ExposureFraction;

    // Stock HunkerDown removes Burning, even without a visible enemy.
    if (bBurning)
        return 130.0;
    if (RangedThreats == 0 || bConcealed)
        return 1.0;
    Result = 13.0 + (1.0 - FClamp(HealthFraction, 0.0, 1.0)) * 24.0
        + FMin(18.0, RangedRisk * 0.4);
    ExposureFraction = FClamp(RangedRisk / 42.0, 0.0, 1.0);
    Result = 1.0 + ExposureFraction * (Result - 1.0);
    if (NearbyMelee > 0)
        Result -= 12.0;
    return FMax(1.0, Result);
}

/** Rank native targets before applying the common follow-up cap. The
 * retained attack depends on the caster and the cost of the same cast.
 * Capping it separately for each index could turn unequal benefits into a
 * tie. Return the original index or INDEX_NONE when no target qualifies.
 */
static function int BestSupportTarget(XComGameState_Unit UnitState, AvailableAction Candidate,
    name AbilityName, const out array<StateObjectReference> AidContacts,
    APX_AidExposure AidExposure, out float BestValue, optional APX_AidReview AidReview)
{
    local XComGameState_Unit TargetUnit;
    local int Index, BestIndex, BestID;
    local float Value;

    BestIndex = INDEX_NONE;
    BestValue = 0.0;
    for (Index = 0; Index < Candidate.AvailableTargets.Length; ++Index)
    {
        TargetUnit = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(
            Candidate.AvailableTargets[Index].PrimaryTarget.ObjectID));
        Value = ScoreSupport(UnitState, TargetUnit, AbilityName, AidContacts, AidExposure, AidReview,
            Candidate.AvailableTargets[Index].PrimaryTarget.ObjectID);
        if (Value > 0.0 && (Value > BestValue || (Value == BestValue && TargetUnit.ObjectID < BestID)))
        {
            BestIndex = Index;
            BestID = TargetUnit.ObjectID;
            BestValue = Value;
        }
    }
    return BestIndex;
}

/** Return the first failed eligibility check in native slot order. */
static function string AidRecipientGate(XComGameState_Unit SourceUnit, XComGameState_Unit TargetUnit)
{
    if (TargetUnit == none)
        return "missing";
    if (!TargetUnit.IsAlive())
        return "dead";
    if (TargetUnit.IsIncapacitated())
        return "incapacitated";
    if (!SourceUnit.IsFriendlyUnit(TargetUnit))
        return "not_friendly";
    if (TargetUnit.IsCivilian())
        return "civilian";
    if (TargetUnit.GetMyTemplate().bIsCosmetic)
        return "cosmetic";
    if (TargetUnit.IsUnitAffectedByEffectName('AidProtocol'))
        return "active";
    return "";
}

/** Score the actual native slot once. Optional evidence receives the same
 * stats and risk as the ranker. Later timing probes have no observer.
 */
static function float ScoreSupport(XComGameState_Unit SourceUnit,
    XComGameState_Unit TargetUnit, name AbilityName,
    array<StateObjectReference> VisibleEnemies, optional APX_AidExposure Exposure,
    optional APX_AidReview AidReview, optional int RecipientID)
{
    local int RangedThreats, NearbyMelee;
    local float Risk, Health, Maximum, Value, KitValue;
    local string Gate;

    if (AbilityName != 'AidProtocol')
        return -10000.0;
    Gate = AidRecipientGate(SourceUnit, TargetUnit);
    if (Gate != "")
    {
        if (AidReview != none)
            AidReview.Reject(RecipientID, Gate);
        return -10000.0;
    }
    Health = TargetUnit.GetCurrentStat(eStat_HP);
    Maximum = TargetUnit.GetMaxStat(eStat_HP);
    if (Exposure != none)
    {
        Risk = Exposure.RiskAt(TargetUnit, TargetUnit.TileLocation, VisibleEnemies);
        RangedThreats = VisibleEnemies.Length;
    }
    else
        Risk = DefensiveRisk(TargetUnit, VisibleEnemies, RangedThreats, NearbyMelee);
    KitValue = 0.0;
    Value = ScoreAidDefense(Health / FMax(1.0, Maximum), Risk, RangedThreats);
    if (Exposure != none)
    {
        Value += Exposure.Bonus + Exposure.GunValue;
        // A small tie-breaker only after a real defense need is established.
        if (Value > 0.0 && TargetUnit == SourceUnit
            && class'APX_MedicalApproach'.static.HasLastKit(SourceUnit))
            KitValue = 4.0;
        Value += KitValue;
    }
    if (AidReview != none)
        AidReview.Price(RecipientID, Health, Maximum, RangedThreats, Risk, Value, Exposure, KitValue);
    return Value;
}

static function float ScoreAidDefense(float HealthFraction, float RangedRisk, int RangedThreats)
{
    if (RangedThreats == 0 || RangedRisk < 6.0)
        return -10000.0;
    return 16.0 + FMin(20.0, RangedRisk * 0.4)
        + (1.0 - FClamp(HealthFraction, 0.0, 1.0)) * 24.0;
}

// Stable labels for the mission recorder; action availability and numeric
// scores are logged separately and remain the evidence for the final choice.
/** Report the planner's installed-mechanism classification for an owned
 * ability. Prefer the actual cached ability when available and use its name for lookup otherwise.
 * This is a handler label, not a promise that a target is qualified.
 */
static function string GetActionReason(XComGameState_Unit UnitState, name AbilityName,
    optional XComGameState_Ability CachedAbility)
{
    local StateObjectReference AbilityRef;
    local XComGameState_Ability Ability;

    if (AbilityName == 'Interact_OpenDoor')
        return "open_selected_crossing";
    if (AbilityName == 'KillZone')
        return "reserve_marked_cone";
    if (AbilityName == 'RocketLauncher')
        return "heavy_rocket";
    if (AbilityName == 'ShredderGun')
        return "heavy_shredder";
    if (AbilityName == 'Insanity')
        return "psi_contest_tiers";
    if (AbilityName == 'Grapple')
        return "grapple_to_selected_endpoint";
    if (AbilityName == 'RunAndGun')
        return "retain_shot_after_move";
    if (AbilityName == 'Demolition')
        return "open_cover_for_ally";
    if (AbilityName == 'Suppression')
        return "remove_reserve_and_reduce_aim";
    if (AbilityName == 'ChainShot')
        return "conditional_second_shot";
    if (default.OverwatchAbilities.Find(AbilityName) != INDEX_NONE)
        return "reserve_reaction_shot";
    if (default.HunkerAbilities.Find(AbilityName) != INDEX_NONE)
    {
        if (UnitState != none && UnitState.IsBurning())
            return "extinguish_burning";
        return "reduce_ranged_risk";
    }
    if (default.SupportAbilities.Find(AbilityName) != INDEX_NONE)
        return "protect_exposed_ally";
    if (default.HealAbilities.Find(AbilityName) != INDEX_NONE)
        return "heal_wounded_ally";
    if (default.StabilizeAbilities.Find(AbilityName) != INDEX_NONE)
        return "stabilize_bleeding_ally";
    if (default.ReloadAbilities.Find(AbilityName) != INDEX_NONE)
        return "restore_ammunition";
    if (default.AttackAbilities.Find(AbilityName) != INDEX_NONE)
        return "damage_and_elimination_chance";
    Ability = CachedAbility;
    if (Ability == none && UnitState != none && `XCOMHISTORY != none)
    {
        AbilityRef = UnitState.FindAbility(AbilityName);
        if (AbilityRef.ObjectID > 0)
            Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(AbilityRef.ObjectID));
    }
    if (HasCombatOwner(UnitState, Ability))
    {
        if (IsSupportedStasis(Ability.GetMyTemplate()))
            return "temporary_single_target_control";
        if (IsSupportedRevival(Ability.GetMyTemplate()))
            return "restore_impaired_ally";
    }
    return "outside_combat_allowlist";
}

/** Detect a second nearly empty primary on a living player-controlled ally. */
private static function bool AnotherLowMagazine(XComGameState_Unit Soldier)
{
    local XComGameState_Unit Other;
    local XComGameState_Item Weapon;

    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Other)
    {
        if (Other == Soldier || !class'APX_SquadPlanner'.static.IsLocalSoldier(Other, Soldier.GetAssociatedPlayerID()))
            continue;
        Weapon = Other.GetItemInSlot(eInvSlot_PrimaryWeapon);
        if (Weapon != none && !Weapon.bRemoved && Weapon.OwnerStateObject.ObjectID == Other.ObjectID
            && Weapon.GetClipSize() > 1 && Weapon.Ammo >= 0 && Weapon.Ammo <= 1)
            return true;
    }
    return false;
}

/** Prefer a paid partial reload to a weak shot only if the existing
 * primary shot still fits the retained typed AP. Re-read all offers after
 * reloading. A second order is never submitted by this comparison.
 */
private static function bool CanStageReload(XComGameState_Unit Soldier, XComGameState_Ability Reload,
    const out GameRulesCache_Unit Cache, const out array<StateObjectReference> Enemies)
{
    local XComGameState_Item Weapon;
    local XComGameState_Ability Shot;
    local APX_BindReload Reader;
    local AvailableAction Row;
    local array<name> Points;
    local int Total, Standard;

    Weapon = Soldier.GetItemInSlot(eInvSlot_PrimaryWeapon);
    if (Weapon == none || Weapon.Ammo != 1 || Weapon.GetClipSize() <= 1 || Soldier.IsConcealed()
        || Soldier.NumActionPoints('standard') < 2 || Cache.UnitObjectRef.ObjectID != Soldier.ObjectID
        || Cache.LastUpdateHistoryIndex != `XCOMHISTORY.GetCurrentHistoryIndex()
        || ReadReloadPointCost(Soldier, Reload, Weapon, Total, Standard) != 1 || Standard < 1
        || !AnotherLowMagazine(Soldier) || class'APX_ActionEconomy'.static.HasVisibleRulerReaction(Soldier, Enemies)
        || class'APX_MissionPlanner'.static.HasActiveMissionDeadline()
        || class'APX_MissionPlanner'.static.HasBleedingSquadmate(Soldier)
        || !class'APX_ActionEconomy'.static.ProjectAfterAction(Reload, Soldier, Points))
        return false;
    Reader = new class'APX_BindReload';
    Shot = Reader.ReadShot(Soldier, Weapon);
    if (Shot == none || !class'APX_MissionPlanner'.static.CanAttackWithActionPoints(Shot, Soldier, Points))
        return false;
    foreach Cache.AvailableActions(Row)
    {
        if (Row.AbilityObjectRef.ObjectID == Shot.ObjectID && Row.AvailableCode == 'AA_Success'
            && Row.bInputTriggered && !Row.bFreeAim && Row.AvailableTargets.Length > 0)
            return true;
    }
    return false;
}
