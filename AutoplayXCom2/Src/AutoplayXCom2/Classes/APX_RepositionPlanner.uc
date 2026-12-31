// Conservative move-and-shot forecasts for already legal basic ranged targets.
// Remote visibility is native; the projected chance is a bounded heuristic.
// Never move a history object to ask the current-position shot calculator about
// a hypothetical tile. The controller evaluates real actions again after moving.
class APX_RepositionPlanner extends Object config(AutoplayXCom2)
    dependson(X2GameRuleset, X2TacticalGameRulesetDataStructures, XComWorldData,
        X2GameRulesetVisibilityDataStructures, X2GrapplePuck);

// An elevated tile is a forecast, not a future native hit preview.
// Keep the historic same-floor candidate search as a reversible fallback.
var config bool EnableElevatedShotForecast;
var config int MaxElevationGainTiles;
var config int HeightForecastDiscount;

struct AttackForecast
{
    var XComGameState_Ability Ability;
    var XComGameState_Unit TargetUnit;
    var X2WeaponTemplate Weapon;
    var int NativeChance;
    // Index into this wounded comparison's AP-qualified pairs only.
    var int PairIndex;
    var int CurrentRangeModifier;
    var int CoverRecovery;
    var float NativeScore;
    var float NominalMissDamage;
    var bool bIgnoreCover;
    var bool bCurrentNativeHeightAdvantage;
};

/** Clamp a current/remote native weapon range-table index; empty tables use index zero. */
static function int RangeBandIndex(int Distance, int Length)
{
    if (Length <= 0)
        return 0;
    return Clamp(Distance, 0, Length - 1);
}

/** Bound a geometric aim projection to 0..95; this is not a native future hit roll. */
static function int ProjectedHitChance(int NativeChance, int RangeDelta, int CoverRecovery)
{
    // Leave uncertainty even when the simple geometric estimate reaches 100%.
    return Clamp(NativeChance + Clamp(RangeDelta + CoverRecovery, -35, 35), 0, 95);
}

// Only add an estimated *new* height benefit. The current native shot
// breakdown already contains any existing bonus and must not be augmented
// a second time. Special-height native state is handled in relative height;
// modded overrides may still differ, hence a configurable discount.
/** Estimate a newly earned native height aim threshold without counting an existing bonus twice. */
static function int ProjectedHeightAimBonus(int CurrentRelativeZ, int CandidateRelativeZ,
    int RequiredZ, int NativeBonus, int UncertaintyDiscount, bool bNativeAlreadyHigh)
{
    if (bNativeAlreadyHigh || RequiredZ <= 0 || NativeBonus <= 0)
        return 0;
    if (CandidateRelativeZ <= CurrentRelativeZ || CurrentRelativeZ >= RequiredZ || CandidateRelativeZ < RequiredZ)
        return 0;
    return Max(0, NativeBonus - Max(0, UncertaintyDiscount));
}

/** Scale only the existing native basic-shot score by estimated hit probability; invalid models return -10000. */
static function float ProjectedShotScore(float NativeScore, int NativeChance, int ProjectedChance)
{
    if (NativeChance <= 0 || NativeScore <= 5.0)
        return -10000.0;
    // For a basic one-target shot, ScoreAttack's damage and kill terms are
    // linear in hit chance, with a constant 5. No crit improvement is invented.
    return 5.0 + (NativeScore - 5.0) * float(ProjectedChance) / float(NativeChance);
}

/** Rank one legal blue move plus an uncertain future basic shot, requiring AP, material gain and no added exposure. */
static function float MoveAndShotScore(float NativeScore, float ProjectedScore,
    int NativeChance, int ProjectedChance, float CurrentRisk, float CandidateRisk,
    float PathCost, int ActionPoints)
{
    if (ActionPoints < 2 || PathCost < 0.0)
        return -10000.0;
    if (ProjectedChance - NativeChance < 12 || ProjectedScore - NativeScore < 8.0)
        return -10000.0;
    if (CandidateRisk > CurrentRisk)
        return -10000.0;
    // Pay for an extra action and its imperfect forecast. Ordinary defensive
    // moves keep their existing score; this value represents the retained shot.
    return ProjectedScore - 6.0 - FMin(8.0, PathCost * 0.2);
}

/** Only a stationary preview may also admit SniperStandardFire. A current
 * sniper shot never provides evidence of the same action after moving.
 */
static function bool SupportsForecast(XComGameState_Ability Ability, optional bool bStationary)
{
    local X2AbilityTemplate Template;
    local X2AbilityToHitCalc_StandardAim Aim;

    if (Ability == none || (Ability.GetMyTemplateName() != 'StandardShot'
        && Ability.GetMyTemplateName() != 'PistolStandardShot'
        && (!bStationary || Ability.GetMyTemplateName() != 'SniperStandardFire')))
        return false;
    Template = Ability.GetMyTemplate();
    if (Template == none || Template.AbilityToHitCalc == none
        || Template.AbilityToHitCalc.Class != class'X2AbilityToHitCalc_StandardAim'
        || X2AbilityTarget_Single(Template.AbilityTargetStyle) == none
        || Template.AbilityMultiTargetStyle != none
        || (Template.TargetingMethod != none && Template.TargetingMethod.default.ProvidesPath))
        return false;
    Aim = X2AbilityToHitCalc_StandardAim(Template.AbilityToHitCalc);
    return !Aim.bMeleeAttack && !Aim.bIndirectFire && !Aim.bReactionFire
        && !Aim.bGuaranteedHit && Aim.FinalMultiplier == 1.0;
}

/** Check current own revealed shooter readiness, two AP and native move, rejecting terrain/status/aim-sensitive cases. */
static function bool CanForecastUnit(XComGameState_Unit UnitState)
{
    if (UnitState == none || `XCOMHISTORY == none || `XWORLD == none
        || !UnitState.IsAbleToAct() || UnitState.IsConcealed()
        || UnitState.NumActionPoints() < 2
        || !class'APX_MissionPlanner'.static.HasLegalMove(UnitState)
        || class'APX_MissionPlanner'.static.ShouldEvacuate(UnitState)
        || class'APX_HazardKnowledge'.static.HasBlockingHazard(UnitState, UnitState.TileLocation))
        return false;
    // These own passives can lose a to-hit bonus after movement. Do not carry
    // the current native bonus into a speculative shot, even if inactive now.
    return UnitState.FindAbility('SteadyHands').ObjectID <= 0
        && UnitState.FindAbility('Aim').ObjectID <= 0;
}

/** Check the best already AP-qualified attack from a proposed clean tile.
 * Returns 1 for a projected single-shot lane, 0 for failed geometry, -1
 * for missing or unsupported evidence. No future hit roll or action is requested.
 */
static function int PoisonExitShotLane(XComGameState_Unit Soldier, TTile Tile,
    XComGameState_Ability Ability, XComGameState_Unit Target)
{
    local X2AbilityTemplate Template;
    local X2AbilityToHitCalc_StandardAim Aim;
    local GameRulesCache_VisibilityInfo Visibility;

    if (Soldier == none || Target == none || Ability == none || Ability.bRemoved
        || Ability.OwnerStateObject.ObjectID != Soldier.ObjectID || `XCOMHISTORY == none
        || `TACTICALRULES == none || `TACTICALRULES.VisibilityMgr == none)
        return -1;
    Template = Ability.GetMyTemplate();
    if (Template == none || Template.AbilityTargetStyle == none
        || Template.AbilityTargetStyle.Class != class'X2AbilityTarget_Single'
        || Template.AbilityMultiTargetStyle != none || Template.AbilityToHitCalc == none
        || Template.AbilityToHitCalc.Class != class'X2AbilityToHitCalc_StandardAim')
        return -1;
    Aim = X2AbilityToHitCalc_StandardAim(Template.AbilityToHitCalc);
    if (Aim.bMeleeAttack || Aim.bIndirectFire || Aim.bReactionFire || Aim.bMultiTargetOnly)
        return -1;
    Visibility.SourceID = Soldier.ObjectID;
    Visibility.TargetID = Target.ObjectID;
    if (!`TACTICALRULES.VisibilityMgr.GetVisibilityInfoFromRemoteLocation(
        Soldier.ObjectID, Tile, Target.ObjectID, Visibility))
        return -1;
    if (!Visibility.bClearLOS || !`TACTICALRULES.VisibilityMgr.EvaluateConditions(Visibility,
            `XCOMHISTORY.GetCurrentHistoryIndex(),
            class'UITacticalHUD_EnemyPreview'.default.LivingHostileGameplayVisibleFilter)
        || !X2AbilityTarget_Single(Template.AbilityTargetStyle).ValidatePrimaryTargetOptionFromRemoteLocation(
            Soldier, Tile, Target))
        return 0;
    return 1;
}

/** Match one current ability in the player's input cache. Only the neutral
 * door interaction may proceed concealed, subject to its own target checks.
 */
static function bool MobilityOffer(XComGameState_Unit Soldier, XComGameState_Ability Ability, int HistoryIndex,
    out GameRulesCache_Unit Cache, out AvailableAction Order)
{
    local AvailableAction Candidate;
    local int Count;

    if (!class'APX_NativeSkill'.static.CurrentActor(Soldier, Ability, HistoryIndex)
        || Ability.GetMyTemplate() == none
        || (Soldier.IsConcealed() && Ability.GetMyTemplateName() != 'Interact_OpenDoor')
        || !class'APX_EnemyKnowledge'.static.HasPlayerInputTrigger(Ability.GetMyTemplate())
        || !`TACTICALRULES.GetGameRulesCache_Unit(Soldier.GetReference(), Cache)
        || Cache.UnitObjectRef.ObjectID != Soldier.ObjectID || Cache.LastUpdateHistoryIndex != HistoryIndex)
        return false;
    foreach Cache.AvailableActions(Candidate)
    {
        if (Candidate.AbilityObjectRef.ObjectID == Ability.ObjectID)
        {
            Order = Candidate;
            ++Count;
        }
    }
    return Count == 1 && Order.bInputTriggered && Order.AvailableCode == 'AA_Success'
        && Ability.CanActivateAbility(Soldier) == 'AA_Success';
}

/** Free activation still needs one usable point and the actual cooldown to be available. */
static function bool FreeMobilityCost(XComGameState_Unit Soldier, XComGameState_Ability Ability)
{
    local X2AbilityTemplate Template;
    local X2AbilityCost_ActionPoints Cost;

    Template = Ability.GetMyTemplate();
    if (Template.AbilityCosts.Length != 1 || Template.AbilityCooldown == none
        || Template.AbilityCooldown.iNumTurns <= 0 || Template.bIsPassive)
        return false;
    Cost = X2AbilityCost_ActionPoints(Template.AbilityCosts[0]);
    return class'APX_BindReload'.static.ValidCost(Cost, false) && Cost.bFreeCost
        && Cost.GetPointCost(Ability, Soldier) == 1
        && class'APX_MissionPlanner'.static.CanAttackWithActionPoints(Ability, Soldier, Soldier.ActionPoints);
}

/** Require precisely the stock self grant. Never write points or invoke the effect. */
static function bool RunInput(XComGameState_Unit Soldier, XComGameState_Ability Ability, const out AvailableAction Order)
{
    local X2AbilityTemplate Template;
    local X2Effect_GrantActionPoints Grant;

    Template = Ability.GetMyTemplate();
    if (Ability.GetMyTemplateName() != 'RunAndGun' || Order.bFreeAim || Order.AvailableTargets.Length != 1
        || Order.AvailableTargets[0].PrimaryTarget.ObjectID != Soldier.ObjectID
        || Order.AvailableTargets[0].AdditionalTargets.Length != 0 || !FreeMobilityCost(Soldier, Ability)
        || Template.Hostility != eHostility_Neutral || Template.AbilityTargetStyle == none
        || Template.AbilityTargetStyle.Class != class'X2AbilityTarget_Self' || Template.AbilityMultiTargetStyle != none
        || Template.AbilityTargetEffects.Length != 1 || Template.CheckTargetConditions(Ability, Soldier, Soldier) != 'AA_Success')
        return false;
    Grant = X2Effect_GrantActionPoints(Template.AbilityTargetEffects[0]);
    return Grant != none && Grant.NumActionPoints == 1 && !Grant.bApplyOnlyWhenOut
        && Grant.SkipWithEffect.Length == 0 && Grant.PointType == class'X2CharacterTemplateManager'.default.RunAndGunActionPoint;
}

/** Verify ordinary points are exhausted on this exact path. Mixed point types are ambiguous. */
static function bool SpendsLastMove(XComGameState_Unit Soldier, const out array<TTile> Path)
{
    local XGUnit Visualizer;
    local X2ReachableTilesCache Cache;
    local XComGameState_Ability Move;
    local X2AbilityCost_ActionPoints Cost;
    local int Available;
    local float Mobility, MaxCost;
    local TTile Origin;

    Available = Soldier.NumActionPointsForMoving();
    if (Path.Length < 2 || Path.Length > 64 || Path[0] != Soldier.TileLocation || Available < 1 || Available > 2
        || Soldier.ActionPoints.Length != Available
        || Soldier.NumActionPoints(class'X2CharacterTemplateManager'.default.StandardActionPoint) != Available
        || !class'APX_MissionPlanner'.static.HasLegalMove(Soldier))
        return false;
    Move = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Soldier.FindAbility('StandardMove').ObjectID));
    if (Move == none || Move.bRemoved || Move.OwnerStateObject.ObjectID != Soldier.ObjectID
        || Move.GetMyTemplate() == none || Move.GetMyTemplate().AbilityCosts.Length != 1)
        return false;
    Cost = X2AbilityCost_ActionPoints(Move.GetMyTemplate().AbilityCosts[0]);
    Visualizer = XGUnit(Soldier.GetVisualizer());
    if (!class'APX_BindReload'.static.ValidCost(Cost, true)
        || Cost.AllowedTypes.Find(class'X2CharacterTemplateManager'.default.RunAndGunActionPoint) != INDEX_NONE
        || Visualizer == none || Visualizer.m_kReachableTilesCache == none)
        return false;
    Cache = Visualizer.m_kReachableTilesCache;
    Cache.GetCacheOriginAndMaxCost(Origin, MaxCost);
    Mobility = Visualizer.GetMobility();
    return Origin == Soldier.TileLocation && Mobility > 0.0 && MaxCost > 0.0
        && class'APX_MissionPlanner'.static.ReadDetonationPathAP(Cache, Path, Mobility, Available, , , MaxCost) == Available;
}

/** Test one legal direct shot against a private list of point types and the prospective endpoint. */
static function bool RunShot(XComGameState_Unit Soldier, const out AvailableAction Candidate,
    const out array<StateObjectReference> Visible, TTile Destination, int HistoryIndex)
{
    local array<name> Points;
    local XComGameState_Ability Shot;
    local XComGameState_Unit Enemy;
    local AvailableTarget Target;

    if (Candidate.AvailableCode != 'AA_Success' || !Candidate.bInputTriggered || Candidate.bFreeAim)
        return false;
    Shot = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Candidate.AbilityObjectRef.ObjectID));
    Points.AddItem(class'X2CharacterTemplateManager'.default.RunAndGunActionPoint);
    if (!SupportsForecast(Shot) || !class'APX_NativeSkill'.static.CurrentActor(Soldier, Shot, HistoryIndex)
        || !class'APX_NativeSkill'.static.DirectInput(Soldier, Shot, Candidate)
        || !class'APX_NativeSkill'.static.FundedWeapon(Soldier, Shot, 0)
        || !class'APX_NativeSkill'.static.DirectWeapon(Shot)
        || !class'APX_MissionPlanner'.static.CanAttackWithActionPoints(Shot, Soldier, Points))
        return false;
    foreach Candidate.AvailableTargets(Target)
    {
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Target.PrimaryTarget.ObjectID));
        if (class'APX_NativeSkill'.static.SafeTarget(Soldier, Shot, Enemy, Target, Visible)
            && PoisonExitShotLane(Soldier, Destination, Shot, Enemy) == 1)
            return true;
    }
    return false;
}

/** Keep the existing route's score. Only request the self action, then plan again from actual history. */
static function bool PrepareRun(XComGameState_Unit Soldier, const out array<TTile> Path,
    const out array<StateObjectReference> Visible, int HistoryIndex, out AvailableAction Order,
    optional int ExpectedID, optional APX_MissionRecorder Recorder, optional float RouteValue)
{
    local GameRulesCache_Unit Cache;
    local AvailableAction Candidate;
    local XComGameState_Ability Ability;
    local bool bReady;

    Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Soldier.FindAbility('RunAndGun').ObjectID));
    if (Ability == none || (ExpectedID > 0 && Ability.ObjectID != ExpectedID)
        || !MobilityOffer(Soldier, Ability, HistoryIndex, Cache, Order) || !RunInput(Soldier, Ability, Order))
        return false;
    if (Visible.Length > 0 && Visible.Length <= 64 && !HasVisibleRuler(Visible)
        && !class'APX_MissionPlanner'.static.ShouldEvacuate(Soldier) && SpendsLastMove(Soldier, Path))
    {
        foreach Cache.AvailableActions(Candidate)
        {
            if (RunShot(Soldier, Candidate, Visible, Path[Path.Length - 1], HistoryIndex))
            {
                bReady = class'APX_NativeSkill'.static.CurrentActor(Soldier, Ability, HistoryIndex);
                break;
            }
        }
    }
    if (Recorder != none)
        Recorder.RecordCombatCheck(Soldier, Ability, HistoryIndex, 0, "run_lane", bReady ? RouteValue : -10000.0);
    return bReady;
}

/** Accept exactly the player cursor ability with an equipped source and no unit or area target. */
static function bool GrappleInput(XComGameState_Unit Soldier, XComGameState_Ability Ability, const out AvailableAction Order)
{
    local X2AbilityTemplate Template;

    Template = Ability.GetMyTemplate();
    return Ability.GetMyTemplateName() == 'Grapple' && Order.bFreeAim && Order.AvailableTargets.Length == 0
        && Template.Hostility == eHostility_Movement && Template.TargetingMethod == class'X2TargetingMethod_Grapple'
        && Template.AbilityTargetStyle != none && Template.AbilityTargetStyle.Class == class'X2AbilityTarget_Cursor'
        && Template.AbilityMultiTargetStyle == none && Template.AbilityTargetEffects.Length == 0
        && Template.AbilityMultiTargetEffects.Length == 0 && FreeMobilityCost(Soldier, Ability)
        && class'APX_NativeSkill'.static.FundedWeapon(Soldier, Ability, 0);
}

/** Match the exact picker coordinate, never a reconstructed tile center or a nearby alternative. */
static function bool GrapplePoint(XComGameState_Unit Soldier, TTile Destination, out vector Point)
{
    local array<GrappleTarget> Options;
    local GrappleTarget Option;
    local UnitPeekSide Peek;
    local TTile Overhang;
    local XComDestructibleActor Window;
    local int Found;

    if (`XWORLD == none || Destination == Soldier.TileLocation || `XWORLD.IsTileOutOfRange(Destination)
        || `XWORLD.IsTileOccupied(Destination) || !class'X2GrapplePuck'.static.HasGrappleLocations(Soldier, Options))
        return false;
    foreach Options(Option)
    {
        if (Option.Tile != Destination)
            continue;
        if (Option.WillBreakWindow || `XWORLD.GetTileCoordinatesFromPosition(Option.TileLocation) != Destination)
            return false;
        Point = Option.TileLocation;
        ++Found;
    }
    return Found == 1 && `XWORLD.IsValidGrappleDestination(Destination, Soldier, Peek, Overhang, Window)
        && Window == none;
}

/** Only an already visible member of a verified, activated group can be omitted from new contact checks. */
static function bool AlreadyActive(StateObjectReference Ref, const out array<StateObjectReference> Visible, int HistoryIndex)
{
    local XComGameState_AIGroup Group;
    local XComGameState_Unit UnitState;

    if (Visible.Find('ObjectID', Ref.ObjectID) == INDEX_NONE)
        return false;
    UnitState = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
    Group = class'APX_ContactEnvelope'.static.VerifiedMeleeContactGroup(UnitState, HistoryIndex);
    return Group != none && Group.bProcessedScamper && !Group.bPendingScamper;
}

/** Grapple_BuildGameState places the soldier directly. Check that landing against a fresh contact snapshot. */
static function bool ClearLanding(XComGameState_Unit Soldier, TTile Destination,
    const out array<StateObjectReference> Visible, int HistoryIndex)
{
    local array<StateObjectReference> Units;
    local array<StateObjectReference> Interactives;
    local array<StateObjectReference> Unconfirmed;
    local StateObjectReference Ref;
    local array<TTile> Landing;
    local int Groups, Members, Detectors, Tiles, Sight;
    local string SnapshotReason, Reason;

    if (class'APX_HazardKnowledge'.static.HasBlockingHazard(Soldier, Destination))
        return false;
    Groups = Clamp(class'APX_ContactEnvelope'.default.MaxGroups, 1, 32);
    Members = Clamp(class'APX_ContactEnvelope'.default.MaxMembers, 1, 128);
    if (!class'APX_ContactEnvelope'.static.BuildSnapshot(Soldier, Units, Interactives, SnapshotReason, Groups, Members))
        return false;
    foreach Units(Ref)
    {
        if (!AlreadyActive(Ref, Visible, HistoryIndex))
            Unconfirmed.AddItem(Ref);
    }
    Landing.AddItem(Soldier.TileLocation);
    Landing.AddItem(Destination);
    Detectors = Clamp(class'APX_ContactEnvelope'.default.MaxDetectors, 1, 64);
    Tiles = 1;
    Sight = Clamp(class'APX_ContactEnvelope'.default.MaxLOS, 1, 512);
    return class'APX_ContactEnvelope'.static.AssessRoute(Soldier, Landing, Unconfirmed, Interactives,
        true, SnapshotReason, 0, Detectors, Tiles, Sight, Reason, true) == 0;
}

/** Substitute only the identical, already selected endpoint. Recheck the picker after all previews. */
static function bool PrepareGrapple(XComGameState_Unit Soldier, TTile Destination,
    const out array<StateObjectReference> Visible, int HistoryIndex, out AvailableAction Order,
    out array<vector> Locations, optional int ExpectedID, optional APX_MissionRecorder Recorder, optional float RouteValue)
{
    local GameRulesCache_Unit Cache;
    local XComGameState_Ability Ability;
    local vector Point;
    local bool bReady;

    Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Soldier.FindAbility('Grapple').ObjectID));
    if (Ability == none || (ExpectedID > 0 && Ability.ObjectID != ExpectedID)
        || !MobilityOffer(Soldier, Ability, HistoryIndex, Cache, Order) || !GrappleInput(Soldier, Ability, Order))
        return false;
    bReady = Visible.Length > 0 && Visible.Length <= 64 && !HasVisibleRuler(Visible)
        && !class'APX_MissionPlanner'.static.ShouldEvacuate(Soldier)
        && Soldier.NumActionPointsForMoving() > 0 && class'APX_MissionPlanner'.static.HasLegalMove(Soldier)
        && GrapplePoint(Soldier, Destination, Point)
        && (ExpectedID == 0 || (Locations.Length == 1 && Locations[0] == Point))
        && ClearLanding(Soldier, Destination, Visible, HistoryIndex)
        && class'APX_NativeSkill'.static.CurrentActor(Soldier, Ability, HistoryIndex);
    if (Recorder != none)
        Recorder.RecordCombatCheck(Soldier, Ability, HistoryIndex, INDEX_NONE, "grapple_landing", bReady ? RouteValue : -10000.0);
    if (!bReady)
        return false;
    Locations.Length = 0;
    Locations.AddItem(Point);
    return true;
}

/** Inspect installed native action-point costs; reject an ability with another legal retained attack after the first. */
static function bool EndsTurnForForecast(XComGameState_Ability Ability,
    XComGameState_Unit UnitState)
{
    local X2AbilityCost Cost;
    local X2AbilityCost_ActionPoints APCost;

    if (Ability == none || Ability.GetMyTemplate() == none || UnitState == none)
        return false;
    // This forecast values one retained shot. A repeatable shot may instead
    // permit two attacks now (SkirmisherStrike, Quickdraw, LightEmUp, etc.).
    // Leave those sequences to action-chain planning rather than losing one
    // of the shots merely because the remaining one would be more accurate.
    foreach Ability.GetMyTemplate().AbilityCosts(Cost)
    {
        APCost = X2AbilityCost_ActionPoints(Cost);
        if (APCost != none && !APCost.bFreeCost && APCost.ConsumeAllPoints(Ability, UnitState))
            return true;
    }
    return false;
}

/** Read only an installed Ruler capability on current visible enemies; never query its current readiness. */
static function bool HasVisibleRuler(const out array<StateObjectReference> VisibleEnemies)
{
    local StateObjectReference EnemyRef;
    local XComGameState_Unit Enemy;
    foreach VisibleEnemies(EnemyRef)
    {
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(EnemyRef.ObjectID));
        // A possible reaction to the extra action is not a next-turn threat.
        // Installed capability is enough to decline; never read its readiness.
        if (Enemy != none && Enemy.FindAbility('AlienRulerActionSystem').ObjectID > 0)
            return true;
    }
    return false;
}

/** Value a declared on-miss damage floor in the same units as ScoreDamage.
 * Bounded and based on effective remaining target health, independent of the
 * installed item's name. No kill or effect-state bonus is assumed.
 */
static function float MissDamageValue(int HitChance, float MissDamage)
{
    return 8.0 * FMax(0.0, MissDamage) * (1.0 - float(Clamp(HitChance, 0, 100)) / 100.0);
}

/** Read the matching loaded upgrade's miss damage for the stock miss effect.
 * Unsupported or ambiguous definitions contribute zero. This uses template
 * fields and known armor/shield, without executing item or effect delegates.
 */
static function float ReadNominalMissDamage(X2AbilityTemplate Template,
    XComGameState_Item Weapon, XComGameState_Unit Target)
{
    local array<name> Names;
    local name UpgradeName;
    local X2Effect Effect;
    local X2Effect_ApplyWeaponDamage Miss;
    local X2ItemTemplateManager Manager;
    local X2WeaponUpgradeTemplate Upgrade;
    local float Damage, Armor, Health;

    foreach Template.AbilityTargetEffects(Effect)
    {
        if (Effect == none || Effect.Class != class'X2Effect_ApplyWeaponDamage')
            continue;
        Miss = X2Effect_ApplyWeaponDamage(Effect);
        if (!Miss.bApplyOnHit && Miss.bApplyOnMiss && Miss.bIgnoreBaseDamage
            && Miss.DamageTag == 'Miss' && Miss.bAllowWeaponUpgrade && Miss.TargetConditions.Length == 0
            && Miss.ApplyChance == 0 && Miss.ApplyChanceFn == none)
            break;
        Miss = none;
    }
    if (Miss == none)
        return 0.0;
    Names = Weapon.GetMyWeaponUpgradeTemplateNames();
    Manager = class'X2ItemTemplateManager'.static.GetItemTemplateManager();
    if (Manager == none || Names.Length > 32)
        return 0.0;
    Armor = Target.GetArmorMitigationForUnitFlag();
    if (Miss.bIgnoreArmor)
        Armor = 0.0;
    foreach Names(UpgradeName)
    {
        if (UpgradeName == '')
            continue;
        Upgrade = X2WeaponUpgradeTemplate(Manager.FindItemTemplate(UpgradeName));
        if (Upgrade == none)
            return 0.0;
        if (Upgrade.BonusDamage.Tag != Miss.DamageTag || Upgrade.BonusDamage.Damage <= Upgrade.BonusDamage.Spread)
            continue;
        if (Damage > 0.0 || (Upgrade.BonusDamage.DamageType != ''
            && Target.IsImmuneToDamage(Upgrade.BonusDamage.DamageType)))
            return 0.0;
        Damage = class'APX_CombatPlanner'.static.PreviewDamageAfterArmor(
            float(Upgrade.BonusDamage.Damage - Upgrade.BonusDamage.Spread),
            Armor, float(Max(0, Upgrade.BonusDamage.Pierce)), 1);
    }
    Health = Target.GetCurrentStat(eStat_HP) + Target.GetCurrentStat(eStat_ShieldHP);
    return FClamp(Damage, 0.0, FMax(0.0, Health));
}

/** Read verified current shots and an optional shot whose only current blocker is no target. */
static function GatherForecasts(XComGameState_Unit UnitState,
    const out array<StateObjectReference> VisibleEnemies, out array<AttackForecast> Forecasts,
    optional out XComGameState_Ability OpeningShot, optional bool bWoundedComparison,
    optional APX_WoundedShots Lines)
{
    local GameRulesCache_Unit Cache;
    local GameRulesCache_VisibilityInfo Visibility;
    local AvailableAction Candidate;
    local AvailableTarget Target;
    local XComGameState_Ability Ability;
    local XComGameState_Item WeaponState;
    local XComGameState_Unit TargetUnit;
    local X2AbilityToHitCalc_StandardAim Aim;
    local ShotBreakdown Breakdown;
    local array<name> RemainingPoints;
    local AttackForecast Forecast;
    local int ActionIndex, TargetIndex, ModifierIndex, Distance;

    Forecasts.Length = 0;
    OpeningShot = none;
    if (`TACTICALRULES == none || `TACTICALRULES.VisibilityMgr == none || !CanForecastUnit(UnitState)
        || VisibleEnemies.Length == 0 || VisibleEnemies.Length > 64
        || HasVisibleRuler(VisibleEnemies)
        || !class'APX_MissionPlanner'.static.ActionPointsAfterBlueMove(UnitState, RemainingPoints)
        || RemainingPoints.Length == 0
        || !`TACTICALRULES.GetGameRulesCache_Unit(UnitState.GetReference(), Cache))
        return;
    if (Lines != none)
        Lines.CheckCache(Cache);
    for (ActionIndex = 0; ActionIndex < Min(64, Cache.AvailableActions.Length); ++ActionIndex)
    {
        Candidate = Cache.AvailableActions[ActionIndex];
        if (!Candidate.bInputTriggered || Candidate.bFreeAim
            || (Candidate.AvailableCode != 'AA_Success' && Candidate.AvailableCode != 'AA_NoTargets'))
            continue;
        Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Candidate.AbilityObjectRef.ObjectID));
        if (!SupportsForecast(Ability) || Ability.OwnerStateObject.ObjectID != UnitState.ObjectID
            || !EndsTurnForForecast(Ability, UnitState)
            || !class'APX_MissionPlanner'.static.CanAttackWithActionPoints(Ability, UnitState, RemainingPoints))
            continue;
        WeaponState = Ability.GetSourceWeapon();
        if (WeaponState == none || X2WeaponTemplate(WeaponState.GetMyTemplate()) == none)
            continue;
        if (Candidate.AvailableCode == 'AA_NoTargets')
        {
            if (OpeningShot == none && WeaponState.Ammo > 0)
                OpeningShot = Ability;
            continue;
        }
        Aim = X2AbilityToHitCalc_StandardAim(Ability.GetMyTemplate().AbilityToHitCalc);
        for (TargetIndex = 0; TargetIndex < Min(8, Candidate.AvailableTargets.Length); ++TargetIndex)
        {
            Target = Candidate.AvailableTargets[TargetIndex];
            TargetUnit = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Target.PrimaryTarget.ObjectID));
            if (Target.AdditionalTargets.Length > 0
                || !class'APX_CombatPlanner'.static.IsVisibleHostile(UnitState, TargetUnit, VisibleEnemies)
                || !`TACTICALRULES.VisibilityMgr.GetVisibilityInfo(UnitState.ObjectID,
                    TargetUnit.ObjectID, Visibility) || !Visibility.bVisibleGameplay)
                continue;
            Forecast.NativeChance = Clamp(Ability.GetShotBreakdown(Target, Breakdown), 0, 100);
            if (Forecast.NativeChance < class'APX_CombatPlanner'.default.MinimumHitChance
                || (!bWoundedComparison && Forecast.NativeChance > 83) || Breakdown.SpecialGuaranteedHit != ''
                || Breakdown.Modifiers.Length > 64)
                continue;
            Forecast.NativeScore = class'APX_CombatPlanner'.static.ScoreAttack(Ability, Target, TargetUnit);
            if (Forecast.NativeScore <= 5.0)
                continue;
            if (Lines != none)
            {
                Forecast.PairIndex = Lines.Match(Ability, WeaponState, TargetUnit, TargetIndex);
                if (Forecast.PairIndex == INDEX_NONE)
                    continue;
            }
            if (bWoundedComparison)
                Forecast.NominalMissDamage = ReadNominalMissDamage(Ability.GetMyTemplate(), WeaponState, TargetUnit);
            Forecast.bCurrentNativeHeightAdvantage = UnitState.HasHeightAdvantageOver(
                TargetUnit, true);
            Forecast.Ability = Ability;
            Forecast.TargetUnit = TargetUnit;
            Forecast.Weapon = X2WeaponTemplate(WeaponState.GetMyTemplate());
            Forecast.bIgnoreCover = Aim.bIgnoreCoverBonus || !TargetUnit.CanTakeCover();
            Forecast.CoverRecovery = 0;
            // A destination with no cover removes these CURRENT native terms.
            // No positive future angle/flanking/crit bonus is manufactured.
            if (!Forecast.bIgnoreCover)
            {
                for (ModifierIndex = 0; ModifierIndex < Breakdown.Modifiers.Length; ++ModifierIndex)
                {
                    if (Breakdown.Modifiers[ModifierIndex].Reason == class'XLocalizedData'.default.TargetLowCover
                        || Breakdown.Modifiers[ModifierIndex].Reason == class'XLocalizedData'.default.TargetHighCover
                        || Breakdown.Modifiers[ModifierIndex].Reason == class'XLocalizedData'.default.BadAngleToTargetCover
                        || Breakdown.Modifiers[ModifierIndex].Reason == class'XLocalizedData'.default.AngleToTargetCover)
                        Forecast.CoverRecovery -= Breakdown.Modifiers[ModifierIndex].Value;
                }
            }
            Distance = UnitState.TileDistanceBetween(TargetUnit);
            Forecast.CurrentRangeModifier = 0;
            if (Forecast.Weapon.RangeAccuracy.Length > 0)
                Forecast.CurrentRangeModifier = Forecast.Weapon.RangeAccuracy[
                    RangeBandIndex(Distance, Forecast.Weapon.RangeAccuracy.Length)];
            Forecasts.AddItem(Forecast);
            if (Forecasts.Length >= 16)
            {
                if (Lines != none)
                    Lines.MarkLimit();
                return;
            }
        }
    }
}

/**
 * Read CURRENT installed PoisonSpit on a nearby living hostile as a risk
 * capability only. Do not inspect cooldown, AI intent or a predicted target.
 * Four tiles is the stock PoisonSpitGlob radius in the supplied WOTC data.
 */
static function bool HasNearbySpitCapability(XComGameState_Unit Soldier,
    const out array<StateObjectReference> KnownEnemies)
{
    local XComGameState_Unit Enemy;
    local int Index;

    if (Soldier == none || KnownEnemies.Length > 64 || `XCOMHISTORY == none)
        return false;
    for (Index = 0; Index < KnownEnemies.Length; ++Index)
    {
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(
            KnownEnemies[Index].ObjectID));
        if (Enemy != none && Enemy.IsAlive() && !Enemy.IsIncapacitated() && !Enemy.bRemoved
            && !Enemy.bRemovedFromPlay && Soldier.IsEnemyUnit(Enemy)
            && Enemy.FindAbility('PoisonSpit').ObjectID > 0
            && class'APX_MissionPlanner'.static.TileDistance(
                Soldier.TileLocation, Enemy.TileLocation) <= 18.0)
            return true;
    }
    return false;
}

/**
 * Read present squadmate tiles once per decision, not per remote movement
 * sample. Downed living allies still count as potential AoE victims.
 * Unknown/oversized rosters fail closed on elective anti-Spit movement.
 */
static function bool ReadNearbyFriendlyTiles(XComGameState_Unit Soldier,
    out array<TTile> FriendTiles)
{
    local XComGameState_Player PlayerState;
    local XGPlayer PlayerVisualizer;
    local XGSquad Squad;
    local XGUnit Member;
    local XComGameState_Unit Friend;
    local array<int> MemberIDs;
    local int Index, Count;

    FriendTiles.Length = 0;
    if (Soldier == none || `XCOMHISTORY == none || `TACTICALRULES == none
        || Soldier.GetAssociatedPlayerID() != `TACTICALRULES.GetLocalClientPlayerObjectID()
        || Soldier.IsRobotic() || Soldier.IsImmuneToDamage('Poison'))
        return false;
    PlayerState = XComGameState_Player(`XCOMHISTORY.GetGameStateForObjectID(
        Soldier.GetAssociatedPlayerID()));
    if (PlayerState == none || PlayerState.GetTeam() != eTeam_XCom)
        return false;
    PlayerVisualizer = XGPlayer(PlayerState.GetVisualizer());
    if (PlayerVisualizer == none || PlayerVisualizer.ObjectID != PlayerState.ObjectID
        || PlayerVisualizer.m_kSquad == none)
        return false;
    Squad = PlayerVisualizer.m_kSquad;
    if (Squad.m_kPlayer != PlayerVisualizer)
        return false;
    Count = Squad.GetNumMembers();
    if (Count <= 0 || Count > 24)
        return false;
    for (Index = 0; Index < Count; ++Index)
    {
        Member = Squad.GetMemberAt(Index);
        if (Member == none || Member.ObjectID <= 0 || MemberIDs.Find(Member.ObjectID) != INDEX_NONE)
            return false;
        MemberIDs.AddItem(Member.ObjectID);
        Friend = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(
            Member.ObjectID));
        if (Friend == none)
            return false;
        if (Friend.ObjectID == Soldier.ObjectID
            || !Friend.IsAlive() || Friend.bRemoved || Friend.bRemovedFromPlay
            || Friend.IsCivilian() || Friend.GetMyTemplate() == none
            || Friend.GetMyTemplate().bIsCosmetic
            || Friend.GetAssociatedPlayerID() != Soldier.GetAssociatedPlayerID()
            || !Soldier.IsFriendlyUnit(Friend) || Friend.IsRobotic()
            || Friend.IsImmuneToDamage('Poison'))
            continue;
        if (FriendTiles.Length >= 12)
            return false;
        FriendTiles.AddItem(Friend.TileLocation);
    }
    return MemberIDs.Find(Soldier.ObjectID) != INDEX_NONE;
}

/**
 * Score only a reduction in *possible shared PoisonSpit victims*. A confirmed
 * high-value native shot remains preferable; losing significant hit chance,
 * increasing exposure, or retaining the same AoE cluster are not rewarded.
 * This geometric estimate is NOT an assertion that the Viper will spit.
 */
static function float ScoreAreaShotMove(float NativeScore, float ProjectedScore,
    int NativeChance, int ProjectedChance, int SharedBefore, int SharedAfter,
    float RiskBefore, float RiskAfter, float PathCost, int OrdinaryAP)
{
    if (OrdinaryAP < 2 || NativeChance < 55 || ProjectedChance < NativeChance - 8)
        return -10000.0;
    if (SharedBefore < 3 || SharedAfter >= SharedBefore || SharedAfter < 1)
        return -10000.0;
    if (NativeScore < 6.0 || ProjectedScore < 6.0)
        return -10000.0;
    if (NativeScore >= 100.0 && NativeChance >= 75)
        return -10000.0;
    if (RiskBefore < 0.0 || RiskAfter < 0.0 || RiskAfter > RiskBefore || PathCost < 0.0)
        return -10000.0;
    return ProjectedScore - 8.0 - FMin(6.0, PathCost * 0.2)
        + FMin(40.0, float(SharedBefore - SharedAfter) * 21.0);
}

/**
 * Weak fallback when a verified blue endpoint could CREATE a personal firing
 * line to a squad-visible target. No native current shot estimate exists:
 * score only reduced shared exposure, below a strong immediate attack.
 */
static function float ScoreOpeningAreaMove(int SharedBefore, int SharedAfter,
    float RiskBefore, float RiskAfter, float PathCost, int OrdinaryAP)
{
    if (OrdinaryAP < 2 || SharedBefore < 3 || SharedAfter >= SharedBefore)
        return -10000.0;
    if (SharedAfter < 1 || RiskBefore < 0.0 || RiskAfter < 0.0 || RiskAfter > RiskBefore || PathCost < 0.0)
        return -10000.0;
    return 18.0 + FMin(22.0, float(SharedBefore - SharedAfter) * 13.0)
        - FMin(6.0, PathCost * 0.2);
}

/** Check the shooter's outbound relationship in HUD order. A failed
 * lookup leaves LOS unknown. A successful lookup can exclude this pair.
 */
private static function string RemoteShotGate(XComGameState_Unit Soldier, TTile Tile,
    const out AttackForecast Forecast, bool bWoundedComparison, out GameRulesCache_VisibilityInfo Visibility)
{
    Visibility.SourceID = Soldier.ObjectID;
    Visibility.TargetID = Forecast.TargetUnit.ObjectID;
    if (!`TACTICALRULES.VisibilityMgr.GetVisibilityInfoFromRemoteLocation(
        Soldier.ObjectID, Tile, Forecast.TargetUnit.ObjectID, Visibility))
        return "missing";
    if (bWoundedComparison && (Visibility.SourceID != Soldier.ObjectID
        || Visibility.TargetID != Forecast.TargetUnit.ObjectID))
        return "missing";
    if (!Visibility.bClearLOS)
        return "blocked";
    if (!`TACTICALRULES.VisibilityMgr.EvaluateConditions(Visibility,
        `XCOMHISTORY.GetCurrentHistoryIndex(),
        class'UITacticalHUD_EnemyPreview'.default.LivingHostileGameplayVisibleFilter))
        return "filtered";
    if (!bWoundedComparison && !Forecast.bIgnoreCover && Visibility.TargetCover != CT_None)
        return "cover";
    if (!X2AbilityTarget_Single(Forecast.Ability.GetMyTemplate().AbilityTargetStyle).
        ValidatePrimaryTargetOptionFromRemoteLocation(Soldier, Tile, Forecast.TargetUnit))
        return "invalid_target";
    return "projected";
}

/**
 * One currently legal basic shot can remain plausible after a blue move
 * without its hit chance materially improving. Check remote CURRENT target
 * conditions and weapon range only; controller must read native actions again.
 */
static function bool ProjectSafeAreaShotAtTile(XComGameState_Unit Soldier,
    TTile Tile, const out array<AttackForecast> Forecasts,
    out float NativeScore, out float ProjectedScore,
    out int NativeChance, out int ProjectedChance, optional bool bWoundedComparison,
    optional APX_WoundedShots Lines)
{
    local AttackForecast Forecast;
    local GameRulesCache_VisibilityInfo Visibility, EmptyVisibility;
    local vector Source, Target;
    local int Distance, RangeModifier, Chance, AimDelta;
    local float Value;
    local string Gate;

    ProjectedScore = -10000.0;
    NativeScore = 0.0;
    NativeChance = 0;
    ProjectedChance = 0;
    if (Soldier == none || `TACTICALRULES == none
        || `TACTICALRULES.VisibilityMgr == none || `XWORLD == none)
        return false;
    Source = `XWORLD.GetPositionFromTileCoordinates(Tile);
    foreach Forecasts(Forecast)
    {
        Visibility = EmptyVisibility;
        Gate = RemoteShotGate(Soldier, Tile, Forecast, bWoundedComparison, Visibility);
        if (Gate != "projected")
        {
            if (Lines != none)
                Lines.Observe(Forecast.PairIndex, Gate, false);
            continue;
        }
        Target = `XWORLD.GetPositionFromTileCoordinates(Forecast.TargetUnit.TileLocation);
        Distance = int(VSize(Source - Target) / class'XComWorldData'.const.WORLD_StepSize);
        RangeModifier = 0;
        if (Forecast.Weapon.RangeAccuracy.Length > 0)
            RangeModifier = Forecast.Weapon.RangeAccuracy[
                RangeBandIndex(Distance, Forecast.Weapon.RangeAccuracy.Length)];
        // A new elevation benefit is deliberately omitted in this policy;
        // never promise a higher chance from an unverified future height state.
        AimDelta = Forecast.CoverRecovery;
        if (bWoundedComparison)
        {
            if (!Forecast.bIgnoreCover && Visibility.TargetCover == CT_MidLevel)
                AimDelta -= class'X2AbilityToHitCalc_StandardAim'.default.LOW_COVER_BONUS;
            if (!Forecast.bIgnoreCover && Visibility.TargetCover == CT_Standing)
                AimDelta -= class'X2AbilityToHitCalc_StandardAim'.default.HIGH_COVER_BONUS;
            if (Forecast.bCurrentNativeHeightAdvantage && Tile.Z < Soldier.TileLocation.Z)
                AimDelta -= class'X2TacticalGameRuleset'.default.UnitHeightAdvantageBonus;
        }
        Chance = ProjectedHitChance(Forecast.NativeChance, RangeModifier - Forecast.CurrentRangeModifier, AimDelta);
        Value = ProjectedShotScore(Forecast.NativeScore, Forecast.NativeChance, Chance);
        if (bWoundedComparison)
            Value += MissDamageValue(Chance, Forecast.NominalMissDamage);
        if (Lines != none)
            Lines.Observe(Forecast.PairIndex, Gate, Value > ProjectedScore);
        if ((bWoundedComparison || Chance >= Forecast.NativeChance - 8) && Value > ProjectedScore)
        {
            NativeScore = Forecast.NativeScore;
            ProjectedScore = Value;
            NativeChance = Forecast.NativeChance;
            ProjectedChance = Chance;
        }
    }
    return ProjectedScore > 0.0;
}

/** Estimate how much of one enemy's standing-shot danger survives the move.
 * Health includes shield HP and damage is after armor. A new lane or
 * missing origin sample gets no cover credit. An unknown endpoint keeps
 * half of the maximum caution. The result is a weight, not a probability.
 */
private static function float RemainingStandingThreat(float EndDamage, float StartExposure,
    float EndExposure, float Health)
{
    local float Severity;

    if (EndDamage == 0.0 || Health <= 0.0)
        return 0.0;
    if (EndDamage < 0.0)
        return 0.5;
    Severity = FClamp(EndDamage / Health, 0.0, 1.0);
    if (StartExposure <= 0.0)
        return Severity;
    return Severity * FClamp(EndExposure / StartExposure, 0.0, 1.0);
}

/** Pair each observed ranged enemy's geometry before and after the move.
 * Take the largest remaining weight so improvement against one shooter
 * cannot cancel an equally dangerous new or unchanged lane from another.
 * The damage outputs are the largest nominal samples at each position.
 */
private static function float ReadWoundedShotExposure(XComGameState_Unit Soldier, TTile Destination,
    const out array<StateObjectReference> VisibleEnemies, int HistoryIndex, float Health,
    out float BeforeDamage, out float AfterDamage, out string Coverage)
{
    local StateObjectReference Ref;
    local XComGameState_Unit Enemy;
    local float StartDamage, EndDamage, StartExposure, EndExposure, LargestWeight;

    BeforeDamage = 0.0;
    AfterDamage = 0.0;
    Coverage = "complete";
    if (VisibleEnemies.Length == 0 || VisibleEnemies.Length > 8)
    {
        BeforeDamage = -1.0;
        AfterDamage = -1.0;
        Coverage = "unavailable";
        return 0.5;
    }
    foreach VisibleEnemies(Ref)
    {
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(
            Ref.ObjectID, eReturnType_Reference, HistoryIndex));
        // The base route already evaluates melee reach. This comparison adds
        // only standing shots and cannot infer other attacks.
        if (Enemy != none && Enemy.IsMeleeOnly())
            continue;
        StartDamage = class'APX_FlankForecast'.static.EstimateStandingShotDamage(
            Soldier, Enemy, Soldier.TileLocation, HistoryIndex, VisibleEnemies, StartExposure);
        EndDamage = class'APX_FlankForecast'.static.EstimateStandingShotDamage(
            Soldier, Enemy, Destination, HistoryIndex, VisibleEnemies, EndExposure);
        if (StartDamage < 0.0 || EndDamage < 0.0)
            Coverage = "partial";
        BeforeDamage = FMax(BeforeDamage, StartDamage);
        AfterDamage = FMax(AfterDamage, EndDamage);
        LargestWeight = FMax(LargestWeight,
            RemainingStandingThreat(EndDamage, StartExposure, EndExposure, Health));
    }
    return LargestWeight;
}

/** Balance the ordinary wounded retreat bonus and loss of the current shot.
 * Keep full priority for material relief with no sampled destination lane.
 * Otherwise scale back the bonus by the paired standing-shot weight.
 * Discount an AP-only retained shot when its geometry is unknown.
 * Credit is the value used for the loss, or -1 when no loss was priced.
 */
static function float ScoreWoundedMove(float BaseScore, float RiskReduction, float Health,
    float ThreatWeight, float Now, float AfterAP, float AfterGeometry, optional out float Credit)
{
    local float Loss, RetreatPenalty;

    Credit = -1.0;

    if (Now <= 0.0 || Health <= 0.0)
        return BaseScore;
    if (RiskReduction >= 8.0 && ThreatWeight <= 0.0)
        return BaseScore;
    RetreatPenalty = 0.0;
    if (RiskReduction >= 8.0)
        RetreatPenalty = 16.0 * FClamp(ThreatWeight, 0.0, 1.0);
    if (AfterGeometry < 0.0)
        AfterGeometry = AfterAP * 0.65;
    Credit = AfterGeometry;
    Loss = FMax(0.0, Now - Credit);
    return class'APX_MissionPlanner'.static.ApplyConstructiveSoftPenalty(BaseScore, Loss + RetreatPenalty);
}

/** Break a near tie for a badly wounded unit that retains AP but loses all
 * lines. Only complete nominal lethal-to-zero relief qualifies. Keep the
 * lost shot priced and bound the advantage to six planner points, even if
 * the raw exposure drop is very large. Aid cannot guarantee survival.
 */
private static function float EscapePremium(float Relief, float Health, float BeforeDamage,
    float AfterDamage, string Coverage, string Basis, float ShotValue)
{
    if (Coverage != "complete" || Basis != "excluded" || Health <= 0.0
        || BeforeDamage < Health || AfterDamage != 0.0 || Relief <= 40.0)
        return 0.0;
    return FClamp((Relief - 40.0) * 0.1 - ShotValue * 0.04, 0.0, 6.0);
}

/** Preserve a verified escape from a lethal cone. If the second move
 * still leaves the wounded soldier in reach, price the lost joint volley
 * on a regenerating attacker. Unknown geometry gives no extra charge.
 */
private static function float LostVolleyCost(XComGameState_Unit Soldier, APX_WoundedShots Lines,
    TTile Destination, int HistoryIndex, float Shot)
{
    local XComGameState_Unit Enemy;
    local APX_ConeReplies Here, Away;
    local int Heal;
    local string TickDetail;
    local array<StateObjectReference> Contact;

    Enemy = Lines.LostTarget;
    if (Enemy == none || !Enemy.IsMeleeOnly() || !Enemy.IsAlive() || Enemy.AffectedByEffects.Length == 0
        || class'APX_RegenerationChoice'.static.ReadTick(`XCOMHISTORY, Enemy, Heal, TickDetail) != "turn_begin"
        || Heal <= 0 || class'APX_SquadPlanner'.static.CountRangedOpeningSupport(Soldier, Enemy, true) < 1)
        return 0.0;
    Contact.AddItem(Enemy.GetReference());
    Here = new class'APX_ConeReplies';
    Away = new class'APX_ConeReplies';
    if (!Here.Evaluate(Soldier, HistoryIndex, Contact, Soldier.TileLocation) || Here.Threat() < 1
        || !Away.Evaluate(Soldier, HistoryIndex, Contact, Destination, Here) || Away.Threat() < 1)
        return 0.0;
    return FMin(12.0, FMin(Shot * 0.4, float(Heal) * 5.0));
}

/** Compare one already-qualified combat endpoint without moving either unit.
 * AfterAP is the existing AP-only estimate of current legal targets. A remote
 * preview can downgrade it or increase it, but never becomes a native action.
 * Unknown damage or missing geometry remains explicit in the decision log.
 */
static function float CompareWoundedMove(XComGameState_Unit Soldier, TTile Destination,
    const out array<StateObjectReference> VisibleEnemies, float BaseScore, float CurrentRisk,
    float DestinationRisk, float BestNow, float AfterAP, APX_WoundedShots Lines, out string Evidence)
{
    local XComGameStateHistory History;
    local XComGameState_Ability OpeningShot;
    local array<AttackForecast> Forecasts;
    local AttackForecast Forecast;
    local float Health, BeforeDamage, AfterDamage, ThreatWeight, AfterGeometry, PairedNative, Score;
    local int HistoryIndex, NativeChance, ProjectedChance;
    local string ShotBasis, ThreatCoverage;
    local float Credit, EscapeValue, LostVolley;

    Evidence = "";
    History = `XCOMHISTORY;
    if (History == none || Soldier == none || BestNow <= 0.0)
        return BaseScore;
    HistoryIndex = History.GetCurrentHistoryIndex();
    if (Lines == none || !Lines.Current(Soldier, HistoryIndex))
    {
        Evidence = "wounded_compare=stale";
        return BaseScore;
    }
    Health = Soldier.GetCurrentStat(eStat_HP) + Soldier.GetCurrentStat(eStat_ShieldHP);
    ThreatWeight = ReadWoundedShotExposure(Soldier, Destination, VisibleEnemies, HistoryIndex, Health,
        BeforeDamage, AfterDamage, ThreatCoverage);
    AfterGeometry = -1.0;
    ShotBasis = "unknown";
    if (AfterAP <= 0.0)
    {
        AfterGeometry = 0.0;
        ShotBasis = "no_current_shot_retained_by_ap";
    }
    else
    {
        GatherForecasts(Soldier, VisibleEnemies, Forecasts, OpeningShot, true, Lines);
        foreach Forecasts(Forecast)
        {
            BestNow = FMax(BestNow, Forecast.NativeScore
                + MissDamageValue(Forecast.NativeChance, Forecast.NominalMissDamage));
        }
        if (ProjectSafeAreaShotAtTile(Soldier, Destination, Forecasts,
            PairedNative, AfterGeometry, NativeChance, ProjectedChance, true, Lines))
            ShotBasis = "nominal_geometry";
        else if (Lines.AllExcluded())
        {
            ShotBasis = "excluded";
            AfterGeometry = 0.0;
        }
        else
            AfterGeometry = -1.0;
    }
    if (History != `XCOMHISTORY || HistoryIndex != History.GetCurrentHistoryIndex()
        || !Lines.Current(Soldier, HistoryIndex))
    {
        Evidence = "wounded_compare=stale";
        return BaseScore;
    }
    Score = ScoreWoundedMove(BaseScore, CurrentRisk - DestinationRisk, Health,
        ThreatWeight, BestNow, AfterAP, AfterGeometry, Credit);
    EscapeValue = EscapePremium(CurrentRisk - DestinationRisk, Health, BeforeDamage,
        AfterDamage, ThreatCoverage, ShotBasis, BestNow);
    Score += EscapeValue;
    LostVolley = 0.0;
    if (AfterAP <= 0.0 && Health > 0.0 && Health <= 2.0 && CurrentRisk - DestinationRisk >= 8.0
        && ThreatWeight <= 0.0 && BeforeDamage <= 0.0 && AfterDamage <= 0.0 && ThreatCoverage == "complete")
    {
        LostVolley = LostVolleyCost(Soldier, Lines, Destination, HistoryIndex, BestNow);
        if (!Lines.Current(Soldier, HistoryIndex))
        {
            Evidence = "wounded_compare=stale";
            return BaseScore;
        }
        Score = class'APX_MissionPlanner'.static.ApplyConstructiveSoftPenalty(Score, LostVolley);
    }
    Lines.Basis = ShotBasis;
    Lines.CurrentValue = BestNow;
    Lines.LineValue = AfterGeometry;
    Lines.PriceCredit = Credit;
    Evidence = "wounded_compare=" $ ShotBasis @ "unit=" $ Soldier.ObjectID @ "shot_now=" $ BestNow
        @ "shot_after_ap=" $ AfterAP @ "shot_after_geometry=" $ AfterGeometry
        @ "paired_chance_now=" $ NativeChance @ "estimated_chance_after=" $ ProjectedChance
        @ "risk_before=" $ CurrentRisk @ "risk_after=" $ DestinationRisk
        @ "effective_hp=" $ Health @ "nominal_incoming_before=" $ BeforeDamage
        @ "nominal_incoming_damage=" $ AfterDamage @ "standing_threat_weight=" $ ThreatWeight
        @ "standing_threat_coverage=" $ ThreatCoverage
        @ "incoming_readiness=unknown score_before=" $ BaseScore @ "score_after=" $ Score
        @ "escape_premium=" $ EscapeValue @ "lost_volley=" $ LostVolley @ Lines.Describe(Destination, Credit);
    return Score;
}

/**
 * Search for a firing line to a squad-visible enemy for an already verified
 * AA_NoTargets shot. The caller has checked its ownership and post-blue AP.
 * The next decision still needs an actual native target.
 */
static function bool OpensSquadContactLane(XComGameState_Unit Soldier, TTile Tile,
    XComGameState_Ability OpeningShot, const out array<StateObjectReference> SquadEnemies)
{
    local XComGameState_Unit Enemy;
    local GameRulesCache_VisibilityInfo Visibility, EmptyVisibility;
    local int Index;

    if (Soldier == none || !SupportsForecast(OpeningShot)
        || SquadEnemies.Length == 0 || SquadEnemies.Length > 24
        || `XCOMHISTORY == none || `TACTICALRULES == none
        || `TACTICALRULES.VisibilityMgr == none)
        return false;
    for (Index = 0; Index < SquadEnemies.Length; ++Index)
    {
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(
            SquadEnemies[Index].ObjectID));
        if (Enemy == none || Enemy.bRemoved || Enemy.bRemovedFromPlay
            || Enemy.GetMyTemplate() == none
            || !class'APX_CombatPlanner'.static.IsVisibleHostile(Soldier, Enemy, SquadEnemies)
            || Enemy.IsMindControlled())
            continue;
        Visibility = EmptyVisibility;
        Visibility.SourceID = Soldier.ObjectID;
        Visibility.TargetID = Enemy.ObjectID;
        if (`TACTICALRULES.VisibilityMgr.GetVisibilityInfoFromRemoteLocation(
                Soldier.ObjectID, Tile, Enemy.ObjectID, Visibility)
            && Visibility.bClearLOS
            && `TACTICALRULES.VisibilityMgr.EvaluateConditions(Visibility,
                `XCOMHISTORY.GetCurrentHistoryIndex(),
                class'UITacticalHUD_EnemyPreview'.default.LivingHostileGameplayVisibleFilter)
            && X2AbilityTarget_Single(OpeningShot.GetMyTemplate().AbilityTargetStyle).
                ValidatePrimaryTargetOptionFromRemoteLocation(Soldier, Tile, Enemy))
            return true;
    }
    return false;
}

/** Read-only remote LOS, cover and target-condition preview; outputs the strongest material basic-shot estimate or false. */
static function bool ProjectAtTile(XComGameState_Unit UnitState, TTile Tile,
    const out array<AttackForecast> Forecasts, out int TargetID, out int NativeChance,
    out int ProjectedChance, out float NativeScore, out float ProjectedScore)
{
    local GameRulesCache_VisibilityInfo Visibility, EmptyVisibility;
    local AttackForecast Forecast;
    local vector SourceLocation, TargetLocation;
    local int Distance, RangeModifier, Chance, HeightBonus;
    local float Value;

    TargetID = 0;
    NativeChance = 0;
    ProjectedChance = 0;
    NativeScore = 0.0;
    ProjectedScore = -10000.0;
    // No downward moves or unsupported rooftop leaps in the speculative
    // forecast. All candidates still need native LOS/target/AP/path/risk checks.
    if (UnitState == none || `TACTICALRULES == none
        || `TACTICALRULES.VisibilityMgr == none || `XCOMHISTORY == none || `XWORLD == none)
        return false;
    if (Tile.Z < UnitState.TileLocation.Z
        || (Tile.Z > UnitState.TileLocation.Z
            && (!default.EnableElevatedShotForecast
                || Tile.Z - UnitState.TileLocation.Z >
                    Clamp(default.MaxElevationGainTiles, 1, 8))))
        return false;
    SourceLocation = `XWORLD.GetPositionFromTileCoordinates(Tile);
    foreach Forecasts(Forecast)
    {
        Visibility = EmptyVisibility;
        Visibility.SourceID = UnitState.ObjectID;
        Visibility.TargetID = Forecast.TargetUnit.ObjectID;
        if (!`TACTICALRULES.VisibilityMgr.GetVisibilityInfoFromRemoteLocation(
            UnitState.ObjectID, Tile, Forecast.TargetUnit.ObjectID, Visibility)
            || !Visibility.bClearLOS
            || !`TACTICALRULES.VisibilityMgr.EvaluateConditions(Visibility,
                `XCOMHISTORY.GetCurrentHistoryIndex(),
                class'UITacticalHUD_EnemyPreview'.default.LivingHostileGameplayVisibleFilter)
            || (!Forecast.bIgnoreCover && Visibility.TargetCover != CT_None)
            || !X2AbilityTarget_Single(Forecast.Ability.GetMyTemplate().AbilityTargetStyle).
                ValidatePrimaryTargetOptionFromRemoteLocation(UnitState, Tile, Forecast.TargetUnit))
            continue;
        TargetLocation = `XWORLD.GetPositionFromTileCoordinates(Forecast.TargetUnit.TileLocation);
        // Match Unit.TileDistanceBetween: world-space length, integer truncation.
        Distance = int(VSize(SourceLocation - TargetLocation) / class'XComWorldData'.const.WORLD_StepSize);
        RangeModifier = 0;
        if (Forecast.Weapon.RangeAccuracy.Length > 0)
            RangeModifier = Forecast.Weapon.RangeAccuracy[RangeBandIndex(Distance, Forecast.Weapon.RangeAccuracy.Length)];
        HeightBonus = ProjectedHeightAimBonus(
            UnitState.TileLocation.Z + UnitState.GetHeightAdvantageBonusZ()
                - Forecast.TargetUnit.TileLocation.Z,
            Tile.Z + UnitState.GetHeightAdvantageBonusZ()
                - Forecast.TargetUnit.TileLocation.Z,
            Max(1, class'X2TacticalGameRuleset'.default.UnitHeightAdvantage),
            class'X2TacticalGameRuleset'.default.UnitHeightAdvantageBonus,
            Clamp(default.HeightForecastDiscount, 0, 20),
            Forecast.bCurrentNativeHeightAdvantage);
        Chance = ProjectedHitChance(Forecast.NativeChance,
            RangeModifier - Forecast.CurrentRangeModifier + HeightBonus,
            Forecast.CoverRecovery);
        Value = ProjectedShotScore(Forecast.NativeScore, Forecast.NativeChance, Chance);
        if (Chance - Forecast.NativeChance >= 12 && Value - Forecast.NativeScore >= 8.0
            && Value > ProjectedScore)
        {
            TargetID = Forecast.TargetUnit.ObjectID;
            NativeChance = Forecast.NativeChance;
            ProjectedChance = Chance;
            NativeScore = Forecast.NativeScore;
            ProjectedScore = Value;
        }
    }
    return TargetID > 0;
}

/**
 * Rejects a speculative flank crossing a tile with greater CURRENT exposure
 * than the origin. This is not a prediction of future movement or reaction.
 * @param OriginRisk Same-unit risk in native current tactical snapshot.
 * @param StepRisk Risk at a proposed native path step (same score units).
 * @return True only if the step does not increase recorded exposure.
 */
static function bool ForecastPathRiskAllowed(float OriginRisk, float StepRisk)
{
    return OriginRisk >= 0.0 && StepRisk >= 0.0 && StepRisk <= OriginRisk;
}

/** Count a distinct non-origin endpoint only when the native cache puts it within one move. */
static function bool IsNativeBlueEndpoint(bool bOrigin, bool bRepeatedHint,
    float PathCost, float Mobility)
{
    return !bOrigin && !bRepeatedHint && PathCost >= 0.0 && PathCost <= Mobility;
}

/**
 * Validates every actual native blue-path tile, not just the endpoint.
 * Shares the controller's bounded explosive-cover budget; when exhausted,
 * fail closed. Does not move units, preview hidden AI actions or grant LOS.
 * @param UnitState Current own unit, not a fabricated future state.
 * @param CandidatePath Actual native cache path, starting at current tile.
 * @param VisibleEnemies Current authorized enemy references.
 * @param Reaches Native current melee estimates aligned to VisibleEnemies.
 * @param Weights Current bounded threat weights.
 * @param OriginRisk Already computed risk of this unit's current tile.
 * @param OriginSupport Initial nearest active squadmate distance, in tiles.
 * @param RemainingTempoCoverChecks Shared remaining tile inspections across squad searches.
 * @return False if any tile is unknown, hazardous, unsupported, risky or
 *         lacks a complete explosive-cover inspection.
 */
static function bool ForecastBluePathSafe(XComGameState_Unit UnitState,
    const out array<TTile> CandidatePath,
    const out array<StateObjectReference> VisibleEnemies,
    const out array<float> Reaches, const out array<float> Weights,
    float OriginRisk, float OriginSupport,
    out int RemainingTempoCoverChecks,
    optional APX_ExplosiveCoverKnowledge ExplosionSnapshot)
{
    local int Step;
    local TTile Destination;

    if (UnitState == none || `XWORLD == none || `XCOMHISTORY == none
        || VisibleEnemies.Length == 0 || VisibleEnemies.Length > 64
        || Reaches.Length != VisibleEnemies.Length || Weights.Length != VisibleEnemies.Length
        || CandidatePath.Length < 2
        || CandidatePath.Length > 64
        || CandidatePath[0] != UnitState.TileLocation
        || RemainingTempoCoverChecks < CandidatePath.Length - 1)
        return false;
    Destination = CandidatePath[CandidatePath.Length - 1];
    if (!class'APX_MissionPlanner'.static.IsSupportedCombatDestination(
            UnitState, Destination))
        return false;
    for (Step = 1; Step < CandidatePath.Length; ++Step)
    {
        if (class'APX_HazardKnowledge'.static.HasBlockingHazard(
                UnitState, CandidatePath[Step])
            || !class'APX_MissionPlanner'.static.IsKnownCombatTile(
                CandidatePath[Step])
            || (!class'APX_FullIntel'.default.EnableFullIntel
                && !class'X2TacticalVisibilityHelpers'.static.CanSquadSeeLocation(
                    UnitState.ControllingPlayer.ObjectID, CandidatePath[Step]))
            // Inspect and charge each visited step before the per-contact LOS queries.
            || class'APX_ExplosiveCoverKnowledge'.static.InspectRiskAtTile(
                UnitState, CandidatePath[Step], VisibleEnemies, RemainingTempoCoverChecks, ExplosionSnapshot) > 0.0
            || !class'APX_MissionPlanner'.static.IsSupportedAdvanceStep(
                OriginSupport, class'APX_MissionPlanner'.static.NearestSupportDistance(
                    UnitState, CandidatePath[Step]))
            || !ForecastPathRiskAllowed(OriginRisk,
                class'APX_MissionPlanner'.static.ExposureRisk(
                    UnitState, CandidatePath[Step],
                    VisibleEnemies, Reaches, Weights)))
            return false;
    }
    return true;
}

/**
 * Return the unique numerical scan stage for executable pure UC tests.
 * Zero=no currently supported native shot, one=no blue endpoints,
 * two=no materially better projected shot, three=no safe whole native path,
 * four=insufficient local score, five=candidate. Neither stage proves a
 * future hit or legal future action.
 */
static function int ForecastScanStage(int SupportedShots,
    int Endpoints, int ImprovedShots, int SafeRoutes, bool bSelected)
{
    if (SupportedShots <= 0)
        return 0;
    if (Endpoints <= 0)
        return 1;
    if (ImprovedShots <= 0)
        return 2;
    if (SafeRoutes <= 0)
        return 3;
    if (!bSelected)
        return 4;
    return 5;
}

/**
 * Map one tested numerical stage to a stable human-readable recorder reason.
 * @return Diagnostic stage label; never a native action availability code.
 */
static function string ForecastScanReason(int SupportedShots,
    int Endpoints, int ImprovedShots, int SafeRoutes, bool bSelected)
{
    local int Stage;
    Stage = ForecastScanStage(SupportedShots, Endpoints,
        ImprovedShots, SafeRoutes, bSelected);
    if (Stage == 0)
        return "no_supported_current_shot";
    if (Stage == 1)
        return "no_native_blue_endpoints";
    if (Stage == 2)
        return "no_material_projected_shot";
    if (Stage == 3)
        return "unsafe_or_unverified_blue_path";
    if (Stage == 4)
        return "nonpositive_move_and_shot_score";
    return "safe_move_and_shot_candidate";
}

// Selected-move telemetry reuses the same bounded projection, never a fake state.
/** Record optional selected movement's estimate from current native actions; never grants a future shot. */
static function bool EvaluateDestination(XComGameState_Unit UnitState, TTile Tile,
    out int TargetID, out int NativeChance, out int ProjectedChance,
    out float NativeAttackScore, out float ProjectedAttackScore)
{
    local array<StateObjectReference> VisibleEnemies;
    local array<AttackForecast> Forecasts;
    class'APX_MissionPlanner'.static.GetVisibleThreats(UnitState, VisibleEnemies);
    GatherForecasts(UnitState, VisibleEnemies, Forecasts);
    return ProjectAtTile(UnitState, Tile, Forecasts, TargetID, NativeChance,
        ProjectedChance, NativeAttackScore, ProjectedAttackScore);
}

/**
 * Scans native first-blue movement endpoints for a future basic shot.
 * No shot is granted: Controller must re-read legal native actions after
 * the actual movement. Shared cover budget is consumed for full paths;
 * diagnostics are advisory and cannot certify native gameplay.
 * @param UnitState Own current revealed 2AP shooter.
 * @param Path Best currently native-reachable blue path or empty.
 * @param Score Heuristic score, -10000 on failure.
 * @param RemainingTempoCoverChecks Shared per-decision cover budget.
 * @param ScanReason Aggregated rejection stage for recorder.
 * @param SupportedShots Current legal basic target models inspected.
 * @param ImprovedShots Future previews clearing material gain gates.
 * @param SafeRoutes Native complete paths passing all safety checks.
 */
static function bool ChooseMove(XComGameState_Unit UnitState,
    out array<TTile> Path, out float Score,
    optional out int RemainingTempoCoverChecks,
    optional out string ScanReason, optional out int SupportedShots,
    optional out int ImprovedShots, optional out int SafeRoutes,
    optional APX_ExplosiveCoverKnowledge ExplosionSnapshot)
{
    local XGUnit Visualizer;
    local XComGameState_Unit FirstSquadEnemy;
    local XComGameState_Ability OpeningShot;
    local array<TTile> Tiles, CandidatePath;
    local array<StateObjectReference> VisibleEnemies, SquadEnemies;
    local array<AttackForecast> Forecasts;
    local array<float> Reaches, Weights;
    local array<TTile> FriendTiles;
    local TTile Tile;
    local float CurrentRisk, CandidateRisk, CurrentSupport, PathCost, Value;
    local float NativeScore, ProjectedScore, RetainedNativeScore, RetainedProjectedScore;
    local float AreaValue, AreaRadius;
    local int SampleIndex, Index, Samples, TargetID, NativeChance, ProjectedChance;
    local int RetainedNativeChance, RetainedProjectedChance;
    local int InspectedEndpoints, SharedBefore, SharedAfter, AreaProbes;
    local bool bSelected, bAreaThreat, bBestArea, bAreaAlternative;
    local APX_BindReload Rescue;
    local XComGameState_Unit Binder;
    local array<StateObjectReference> RescueEnemies;

    Path.Length = 0;
    Score = -10000.0;
    SupportedShots = 0;
    ImprovedShots = 0;
    SafeRoutes = 0;
    ScanReason = "not_ready_for_forecast";
    if (!CanForecastUnit(UnitState))
        return false;
    class'APX_MissionPlanner'.static.GetVisibleThreats(UnitState, VisibleEnemies);
    GatherForecasts(UnitState, VisibleEnemies, Forecasts, OpeningShot);
    SupportedShots = Forecasts.Length;
    // Only present, installed Viper capability plus a compact ACTUAL squad
    // formation can justify changing an otherwise good shot. Neither cooldown
    // nor future AI target/spit accuracy is considered.
    bAreaThreat = (Forecasts.Length > 0 || OpeningShot != none)
        && HasNearbySpitCapability(UnitState, VisibleEnemies)
        && ReadNearbyFriendlyTiles(UnitState, FriendTiles);
    if (bAreaThreat)
    {
        AreaRadius = FMax(4.0, class'APX_MissionPlanner'.default.SquadAreaRiskRadiusTiles);
        SharedBefore = class'APX_MissionPlanner'.static.WorstSharedAreaTargets(
            UnitState.TileLocation, FriendTiles, AreaRadius);
        bAreaThreat = SharedBefore >= 3;
        if (bAreaThreat)
            class'APX_MissionPlanner'.static.GetImmediateThreats(UnitState, SquadEnemies);
    }
    // A current AA_NoTargets entry with verified post-blue AP can open
    // a lane on a confirmed sustain. Never turn its reference into an order.
    if (OpeningShot != none && Forecasts.Length == 0 && !UnitState.IsConcealed())
    {
        // VisibleEnemies is the movement threat list, including full intel.
        // The victim link proves active combat even outside squad sight.
        Rescue = new class'APX_BindReload';
        Binder = Rescue.FindSource(UnitState, VisibleEnemies);
        if (Binder != none)
        {
            RescueEnemies.AddItem(Binder.GetReference());
            bAreaThreat = false;
        }
    }
    if (Binder == none && Forecasts.Length == 0 && (!bAreaThreat || OpeningShot == none || SquadEnemies.Length == 0))
    {
        ScanReason = ForecastScanReason(0, 0, 0, 0, false);
        return false;
    }
    Visualizer = XGUnit(UnitState.GetVisualizer());
    if (Visualizer == none || Visualizer.m_kReachableTilesCache == none)
    {
        ScanReason = "native_reachable_cache_missing";
        return false;
    }
    Visualizer.m_kReachableTilesCache.UpdateTileCacheIfNeeded();
    Visualizer.m_kReachableTilesCache.GetAllPathableTiles(Tiles, Visualizer.GetMobility());
    if (Tiles.Length == 0)
    {
        ScanReason = ForecastScanReason(SupportedShots, 0, 0, 0, false);
        return false;
    }
    if (Forecasts.Length > 0)
        Tiles.InsertItem(0, Visualizer.m_kReachableTilesCache.GetClosestReachableDestination(
            Forecasts[0].TargetUnit.TileLocation));
    else
    {
        // With no current native shot, remote squad vision may reveal a legal
        // personal lane after moving, but only the next decision can fire.
        FirstSquadEnemy = Binder;
        if (FirstSquadEnemy == none)
            FirstSquadEnemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(
                SquadEnemies[0].ObjectID));
        if (FirstSquadEnemy == none)
        {
            ScanReason = "squad_target_unavailable";
            return false;
        }
        Tiles.InsertItem(0, Visualizer.m_kReachableTilesCache.GetClosestReachableDestination(
            FirstSquadEnemy.TileLocation));
    }
    Samples = Min(64, Tiles.Length);
    class'APX_MissionPlanner'.static.GetMeleeThreatReaches(UnitState, VisibleEnemies, Reaches);
    class'APX_MissionPlanner'.static.GetThreatWeights(UnitState, VisibleEnemies, Weights);
    CurrentRisk = class'APX_MissionPlanner'.static.ExposureRisk(UnitState, UnitState.TileLocation,
        VisibleEnemies, Reaches, Weights);
    CurrentSupport = class'APX_MissionPlanner'.static.NearestSupportDistance(UnitState, UnitState.TileLocation);
    for (SampleIndex = 0; SampleIndex < Samples; ++SampleIndex)
    {
        Index = 0;
        if (SampleIndex > 0 && Samples > 1)
            Index = 1 + ((SampleIndex - 1) * (Tiles.Length - 2)) / Max(1, Samples - 2);
        Tile = Tiles[Index];
        PathCost = Visualizer.m_kReachableTilesCache.GetPathCostToTile(Tile);
        if (!IsNativeBlueEndpoint(Tile == UnitState.TileLocation,
            SampleIndex > 0 && Tile == Tiles[0], PathCost, Visualizer.GetMobility()))
            continue;
        ++InspectedEndpoints;
        if (Tile.Z < UnitState.TileLocation.Z
            || (Tile.Z > UnitState.TileLocation.Z
                && (!default.EnableElevatedShotForecast
                    || Tile.Z - UnitState.TileLocation.Z >
                        Clamp(default.MaxElevationGainTiles, 1, 8)))
            || class'APX_MissionPlanner'.static.TileDistance(Tile, UnitState.TileLocation) < 1.0
            || class'APX_HazardKnowledge'.static.HasBlockingHazard(UnitState, Tile)
            || !class'APX_MissionPlanner'.static.IsKnownCombatTile(Tile)
            || !class'APX_MissionPlanner'.static.IsSupportedCombatDestination(UnitState, Tile)
            || !class'APX_MissionPlanner'.static.IsSupportedAdvanceDestination(CurrentSupport,
                class'APX_MissionPlanner'.static.NearestSupportDistance(UnitState, Tile)))
            continue;
        CandidateRisk = class'APX_MissionPlanner'.static.ExposureRisk(UnitState, Tile,
            VisibleEnemies, Reaches, Weights);
        if (CandidateRisk > CurrentRisk)
            continue;
        Value = -10000.0;
        if (Forecasts.Length > 0
            && ProjectAtTile(UnitState, Tile, Forecasts, TargetID, NativeChance,
                ProjectedChance, NativeScore, ProjectedScore))
            Value = MoveAndShotScore(NativeScore, ProjectedScore,
                NativeChance, ProjectedChance, CurrentRisk, CandidateRisk,
                PathCost, UnitState.NumActionPoints());
        if (Binder != none && OpensSquadContactLane(UnitState, Tile, OpeningShot, RescueEnemies))
            Value = Rescue.LaneValue(CurrentRisk, CandidateRisk, PathCost);
        AreaValue = -10000.0;
        // Shared-area improvement is a separate, bounded alternative to a
        // better firing angle: 12 extra remote probes maximum per decision.
        if (bAreaThreat && AreaProbes < 12)
        {
            SharedAfter = class'APX_MissionPlanner'.static.WorstSharedAreaTargets(
                Tile, FriendTiles, AreaRadius);
            if (SharedAfter < SharedBefore)
            {
                ++AreaProbes;
                if (Forecasts.Length > 0
                    && ProjectSafeAreaShotAtTile(UnitState, Tile, Forecasts,
                        RetainedNativeScore, RetainedProjectedScore,
                        RetainedNativeChance, RetainedProjectedChance))
                    AreaValue = ScoreAreaShotMove(
                        RetainedNativeScore, RetainedProjectedScore,
                        RetainedNativeChance, RetainedProjectedChance,
                        SharedBefore, SharedAfter, CurrentRisk, CandidateRisk,
                        PathCost, UnitState.NumActionPoints());
                else if (Forecasts.Length == 0
                    && OpensSquadContactLane(UnitState, Tile, OpeningShot, SquadEnemies))
                    AreaValue = ScoreOpeningAreaMove(
                        SharedBefore, SharedAfter, CurrentRisk, CandidateRisk,
                        PathCost, UnitState.NumActionPoints());
            }
        }
        bAreaAlternative = AreaValue > Value;
        if (bAreaAlternative)
            Value = AreaValue;
        if (Value <= -1000.0)
            continue;
        ++ImprovedShots;
        if (Value <= Score)
            continue;
        CandidatePath.Length = 0;
        if (!Visualizer.m_kReachableTilesCache.BuildPathToTile(Tile, CandidatePath)
            || CandidatePath.Length < 2 || CandidatePath[CandidatePath.Length - 1] != Tile)
            continue;
        if (!ForecastBluePathSafe(UnitState, CandidatePath, VisibleEnemies,
            Reaches, Weights, CurrentRisk, CurrentSupport,
            RemainingTempoCoverChecks, ExplosionSnapshot))
            continue;
        ++SafeRoutes;
        Path = CandidatePath;
        Score = Value;
        bBestArea = bAreaAlternative;
    }
    bSelected = Path.Length >= 2 && Score > 0.0;
    if (Binder != none)
        ScanReason = bSelected ? "bind_rescue_lane" : "no_safe_bind_lane";
    else if (bSelected && bBestArea)
        ScanReason = SupportedShots > 0
            ? "area_spit_reposition_retains_shot"
            : "area_spit_reposition_opens_squad_lane";
    else
        ScanReason = ForecastScanReason(SupportedShots, InspectedEndpoints,
            ImprovedShots, SafeRoutes, bSelected);
    return bSelected;
}
