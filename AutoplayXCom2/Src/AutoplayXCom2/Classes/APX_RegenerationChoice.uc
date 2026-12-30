/** One nominal turn-begin heal for a visible target of an ordinary last-AP
 * shot. Never consult enemy AP, ammo or cooldowns, run a tick or submit state.
 * Recording is optional and cannot change the comparison.
 */
class APX_RegenerationChoice extends Object
    dependson(X2GameRuleset, XComGameState_Ability, X2TacticalGameRulesetDataStructures);

/** Highest integer through which every damage value is exact in a binary32 float. */
const ExactDamageLimit = 16777216;

/** Highest pre-adjustment shot with relevant evidence for one acting unit. */
struct ShotObservation
{
    var int SoldierID, AbilityID, TargetID;
    var float Before;
    var string Detail;
};

/** Relative weight and post-armor damage. A zero-damage hit is still a hit. */
struct DamageWeight
{
    var float Damage;
    var int Weight;
    var bool bMiss;
};

/** Private scratch data for one confirmed XCOM shot. Each share is in
 * percentage points. Accumulate joint weights before normalizing once.
 */
struct SingleShotTally
{
    var int NormalShare, CritShare, GrazeShare;
    var float Health, Armor, Shield;
    var int Pierce, LethalWeight;
    var int DamageThreshold, ThresholdWeight;
    var float LossWeight, ShieldWeight, HealBudget, HealWeight;
};

/** Mean result for one observed opening roll, before weighting its probability. */
struct FollowUpOutcome
{
    var float KillX, KillY, Loss;
};

/** Difficulty-scaled XCOM modifiers for one confirmed StandardAim calculator.
 * The factor is multiplicative. All other adjustments are percentage points.
 */
struct AimModifiers
{
    var float BaseFactor;
    var int Minimum, Cap, PerMiss, SquadBonus;
};

var private array<ShotObservation> Rows;
var private XComGameStateHistory ObservedHistory;
var private XComGameState ObservedFrame;

/** HP restored because of this hit, relative to healing the existing wound
 * without the shot. Shield loss is durable here. A lethal hit gets no tick.
 */
static function float ExtraHealing(float Health, float Maximum, float Shield, float Damage, float Heal)
{
    local float AfterHit;

    if (Health <= 0.0 || Health > Maximum || Shield < 0.0 || Heal <= 0.0 || Damage <= Shield)
        return 0.0;
    AfterHit = Health - (Damage - Shield);
    if (AfterHit <= 0.0)
        return 0.0;
    return FMax(0.0, FMin(Heal, Maximum - AfterHit) - FMin(Heal, Maximum - Health));
}

/** Match ScoreDamage's two equally weighted damage endpoints. Only the
 * ordinary success share has this preview. Preserve crit, graze, miss and
 * elimination utility when their separate damage cannot be established.
 */
static function float ExpectedRecovery(float Health, float Maximum, float Shield,
    float Low, float High, float Heal, int Success)
{
    if (Success <= 0 || Success > 100 || Low < 0.0 || Low > High)
        return 0.0;
    return (ExtraHealing(Health, Maximum, Shield, Low, Heal)
        + ExtraHealing(Health, Maximum, Shield, High, Heal)) * 0.5 * float(Success) / 100.0;
}

/** Both single-shot readers require a visible table without any special
 * result slots. The older two-shooter path also excludes crit and graze.
 */
private static function bool HasSingleShotTable(const out ShotBreakdown Breakdown)
{
    local int Index;

    if (Breakdown.HideShotBreakdown || Breakdown.bIsMultiShot || Breakdown.MultiShotHitChance != 0
        || Breakdown.SpecialGuaranteedHit != '' || Breakdown.SpecialCritLabel != "")
        return false;
    for (Index = 0; Index < eHit_MAX; ++Index)
    {
        if (Index != eHit_Success && Index != eHit_Crit && Index != eHit_Graze && Index != eHit_Miss
            && Breakdown.ResultTable[Index] != 0)
            return false;
    }
    return true;
}

/** Return the ordinary hit percentage (including 0) or -1 if this existing
 * preview cannot be represented by success and miss alone. Pass the raw
 * GetShotBreakdown result before clamping. The caller must separately rule
 * out damage on a miss and effects that change the rolled result.
 */
static function int OrdinaryHitChance(const out ShotBreakdown Breakdown, int RawChance)
{
    if (!HasSingleShotTable(Breakdown) || RawChance < 0 || RawChance > 100
        || Breakdown.FinalHitChance != RawChance
        || Breakdown.ResultTable[eHit_Success] != RawChance
        || Breakdown.ResultTable[eHit_Crit] != 0 || Breakdown.ResultTable[eHit_Graze] != 0
        || Breakdown.ResultTable[eHit_Miss] != 100 - RawChance)
        return -1;
    return RawChance;
}

/** Count living XCOM units as StandardAim does, including other XCOM owners.
 * By default require two distinct, present shooters controlled by this
 * player. A single native action explicitly omits the second soldier.
 * Return -1 if either is missing or the living count cannot be established.
 */
static function int CountAimSoldiers(XComGameStateHistory History, int PlayerID, int FirstID, int SecondID,
    optional bool bSingle)
{
    local XComGameState_Unit UnitState;
    local X2CharacterTemplate Character;
    local int Living;
    local bool bFirst, bSecond;

    if (FirstID <= 0 || FirstID == SecondID || (bSingle && SecondID != 0) || (!bSingle && SecondID <= 0))
        return -1;
    Living = 0;
    bFirst = false;
    bSecond = false;
    foreach History.IterateByClassType(class'XComGameState_Unit', UnitState)
    {
        if (UnitState.GetTeam() != eTeam_XCom || UnitState.bRemovedFromPlay || !UnitState.IsAlive())
            continue;
        Character = UnitState.GetMyTemplate();
        if (Character == none)
            return -1;
        if (Character.bIsCosmetic)
            continue;
        ++Living;
        if (UnitState.ObjectID == FirstID || UnitState.ObjectID == SecondID)
        {
            if (UnitState.bRemoved || UnitState.GetAssociatedPlayerID() != PlayerID)
                return -1;
            bFirst = bFirst || UnitState.ObjectID == FirstID;
            bSecond = bSecond || UnitState.ObjectID == SecondID;
        }
    }
    if (!bFirst || (!bSingle && !bSecond))
        return -1;
    return Living;
}

/** Read one current offensive shot's configured modifiers using the native
 * tactical scalers. Reject incomplete arrays, overrides of the class threshold
 * used by the miss counter and unsupported calculators. Ignore Mods on failure.
 */
private static function bool ReadAimModifiers(XComGameState_Ability Ability, int Living, int Levels,
    out AimModifiers Mods, optional bool bStationary)
{
    local X2AbilityTemplate Template;
    local X2AbilityToHitCalc_StandardAim Aim;
    local int Lost, PerLost;

    if (!class'APX_RepositionPlanner'.static.SupportsForecast(Ability, bStationary))
        return false;
    Template = Ability.GetMyTemplate();
    Aim = X2AbilityToHitCalc_StandardAim(Template.AbilityToHitCalc);
    if (Template.Hostility != eHostility_Offensive || Template.AbilityMultiTargetEffects.Length != 0
        || Aim.bHitsAreCrits || Aim.bMultiTargetOnly || Aim.NormalSquadSize <= 0
        || Aim.BaseXComHitChanceModifier.Length != Levels || Aim.MissStreakChanceAdjustment.Length != Levels
        || Aim.SoldiersLostXComHitChanceAdjustment.Length != Levels)
        return false;

    Mods.Minimum = Aim.ReasonableShotMinimumToEnableAimAssist;
    Mods.Cap = Aim.MaxAimAssistScore;
    if (Mods.Minimum <= 0 || Mods.Minimum > 100 || Mods.Cap <= 0 || Mods.Cap > 100
        || Mods.Minimum != class'X2AbilityToHitCalc_StandardAim'.default.ReasonableShotMinimumToEnableAimAssist)
        return false;

    Mods.BaseFactor = `ScaleTacticalArrayFloat(Aim.BaseXComHitChanceModifier);
    Mods.PerMiss = `ScaleTacticalArrayInt(Aim.MissStreakChanceAdjustment);
    PerLost = `ScaleTacticalArrayInt(Aim.SoldiersLostXComHitChanceAdjustment);
    Lost = Max(0, Aim.NormalSquadSize - Living);
    if (Mods.BaseFactor <= 0.0 || Mods.PerMiss < 0 || PerLost < 0
        || float(Lost) * float(PerLost) >= float(MaxInt))
        return false;
    Mods.SquadBonus = Lost * PerLost;
    return true;
}

/** Read the local player's shared miss streak and both shooters' modifiers
 * in the frame that supplied the previews. Return -1 on missing or stale data.
 */
private static function int ReadAimSnapshot(XComGameState Frame, XComGameState_Ability First,
    XComGameState_Ability Second, out AimModifiers Opening, out AimModifiers Reply)
{
    local XComGameStateHistory History;
    local XComGameState_Player PlayerState;
    local int PlayerID, Living, Difficulty, Levels, HistoryIndex;

    History = `XCOMHISTORY;
    if (History == none || `TACTICALRULES == none || Frame == none)
        return -1;
    HistoryIndex = History.GetCurrentHistoryIndex();
    if (HistoryIndex < 0 || Frame.HistoryIndex != HistoryIndex || History.GetGameStateFromHistory(HistoryIndex) != Frame
        || First == none || Second == none || First.bRemoved || Second.bRemoved
        || First.ObjectID <= 0 || Second.ObjectID <= 0
        || History.GetGameStateForObjectID(First.ObjectID) != First
        || History.GetGameStateForObjectID(Second.ObjectID) != Second)
        return -1;

    PlayerID = `TACTICALRULES.GetLocalClientPlayerObjectID();
    if (PlayerID <= 0)
        return -1;
    PlayerState = XComGameState_Player(History.GetGameStateForObjectID(PlayerID));
    if (PlayerState == none || PlayerState.bRemoved || PlayerState.ObjectID != PlayerID
        || PlayerState.GetTeam() != eTeam_XCom || PlayerState.MissStreak < 0 || PlayerState.MissStreak == MaxInt)
        return -1;

    Difficulty = `TacticalDifficultySetting;
    Levels = class'UIShellDifficulty'.default.TacticalIndexThresholds.Length - 1;
    if (Difficulty < 0 || Difficulty >= Levels)
        return -1;
    Living = CountAimSoldiers(History, PlayerID, First.OwnerStateObject.ObjectID, Second.OwnerStateObject.ObjectID);
    if (Living < 0 || !ReadAimModifiers(First, Living, Levels, Opening, true)
        || !ReadAimModifiers(Second, Living, Levels, Reply, true))
        return -1;

    if (History != `XCOMHISTORY || History.GetCurrentHistoryIndex() != HistoryIndex
        || History.GetGameStateFromHistory(HistoryIndex) != Frame
        || `TACTICALRULES == none || `TACTICALRULES.GetLocalClientPlayerObjectID() != PlayerID
        || Difficulty != `TacticalDifficultySetting)
        return -1;
    return PlayerState.MissStreak;
}

/** Project an ordinary XCOM hit percentage from validated inputs. Truncate
 * before adding bonuses. Only a miss can be converted on the original roll,
 * so a cap below BaseChance never downgrades a hit. Return -1 on overflow.
 */
private static function int AssistedChance(int BaseChance, int Streak, const out AimModifiers Mods)
{
    local int Adjusted;
    local float Scaled;

    Scaled = float(BaseChance) * Mods.BaseFactor;
    if (Scaled >= float(MaxInt))
        return -1;
    Adjusted = int(Scaled);
    if (BaseChance >= Mods.Minimum)
    {
        if (float(Adjusted) + float(Streak) * float(Mods.PerMiss) + float(Mods.SquadBonus) >= float(MaxInt))
            return -1;
        Adjusted += Streak * Mods.PerMiss + Mods.SquadBonus;
    }
    return Max(BaseChance, Min(Adjusted, Mods.Cap));
}

/** Apply current XCOM assistance to one native slot using the squad count
 * captured for this action. Never advance the streak or forecast a reply.
 * A negative result indicates an unsupported calculator or stale difficulty.
 */
static function int StandardChance(XComGameState_Ability Ability, int Living, int Difficulty,
    int Streak, int RawChance)
{
    local AimModifiers Mods;
    local int Levels;

    Levels = class'UIShellDifficulty'.default.TacticalIndexThresholds.Length - 1;
    if (Living < 1 || Difficulty < 0 || Difficulty >= Levels || Difficulty != `TacticalDifficultySetting
        || Streak < 0 || Streak == MaxInt || RawChance < 0 || !ReadAimModifiers(Ability, Living, Levels, Mods, true))
        return -1;
    return AssistedChance(Min(RawChance, 100), Streak, Mods);
}

/** Price a fresh reply from the actual current streak. The spent opener
 * identifies the other local actor only. No predicted streak is reused.
 */
static function bool CurrentReplyChances(XComGameState Frame, XComGameState_Ability Reply,
    XComGameState_Ability Spent, const out ShotBreakdown X, int RawX,
    const out ShotBreakdown Y, int RawY, out int ChanceX, out int ChanceY)
{
    local AimModifiers ActiveMods, SpentMods;
    local int Streak;

    ChanceX = 0;
    ChanceY = 0;
    if (OrdinaryHitChance(X, RawX) < 0 || OrdinaryHitChance(Y, RawY) < 0)
        return false;
    Streak = ReadAimSnapshot(Frame, Reply, Spent, ActiveMods, SpentMods);
    if (Streak < 0)
        return false;
    ChanceX = AssistedChance(RawX, Streak, ActiveMods);
    ChanceY = AssistedChance(RawY, Streak, ActiveMods);
    return ChanceX >= 0 && ChanceY >= 0;
}

/** Supply three raw previews from Frame for B on X and A on X or Y.
 * Only confirm effects after excluding result changes and damage on misses.
 * Return B's percentage and A's two pairs of percentages, or false and
 * five zeros. No rolls, state changes or assumptions about target legality.
 */
static function bool ReadFollowUpChances(XComGameState Frame, XComGameState_Ability First, XComGameState_Ability Second,
    bool bEffectsConfirmed, const out ShotBreakdown PreviewB, int RawB, const out ShotBreakdown PreviewX, int RawX,
    const out ShotBreakdown PreviewY, int RawY, out int ChanceB, out int HitX, out int HitY, out int MissX, out int MissY)
{
    local AimModifiers Opening, Reply;
    local int Streak, AfterMiss, FirstChance, XHit, YHit, XMiss, YMiss;

    ChanceB = 0;
    HitX = 0;
    HitY = 0;
    MissX = 0;
    MissY = 0;
    if (!bEffectsConfirmed || OrdinaryHitChance(PreviewB, RawB) < 0
        || OrdinaryHitChance(PreviewX, RawX) < 0 || OrdinaryHitChance(PreviewY, RawY) < 0)
        return false;
    Streak = ReadAimSnapshot(Frame, First, Second, Opening, Reply);
    if (Streak < 0)
        return false;

    AfterMiss = Streak;
    if (RawB >= Opening.Minimum)
        ++AfterMiss;
    FirstChance = AssistedChance(RawB, Streak, Opening);
    XHit = AssistedChance(RawX, 0, Reply);
    YHit = AssistedChance(RawY, 0, Reply);
    XMiss = AssistedChance(RawX, AfterMiss, Reply);
    YMiss = AssistedChance(RawY, AfterMiss, Reply);
    if (FirstChance < 0 || XHit < 0 || YHit < 0 || XMiss < 0 || YMiss < 0)
        return false;
    ChanceB = FirstChance;
    HitX = XHit;
    HitY = YHit;
    MissX = XMiss;
    MissY = YMiss;
    return true;
}

/** Estimate one target's elimination probability (0..1) and expected shield
 * plus HP loss, discounting only healing caused by these shots. Use fixed
 * post-armor damage and independent ordinary-hit percentages, with harmless
 * misses and at most one known heal after both attacks. Pass 0,0 for an
 * absent second shot and zero Heal only for confirmed absence of healing.
 * Negative inputs denote missing evidence. Failure clears both outputs.
 */
static function bool EstimateShotPair(float Health, float Maximum, float Shield, float Heal,
    float FirstDamage, int FirstSuccess, float SecondDamage, int SecondSuccess,
    out float KillChance, out float ExpectedLoss)
{
    local int FirstOnly, SecondOnly, Both, KillWeight;
    local float Capacity, CombinedDamage;

    KillChance = 0.0;
    ExpectedLoss = 0.0;
    if (Health <= 0.0 || Health > Maximum || Shield < 0.0 || Heal < 0.0
        || FirstDamage < 0.0 || FirstSuccess < 0 || FirstSuccess > 100
        || SecondDamage < 0.0 || SecondSuccess < 0 || SecondSuccess > 100)
        return false;

    // Weights out of 10000. Two misses contribute zero. A lethal first hit
    // ends that branch regardless of the second shooter's chance.
    Capacity = Health + Shield;
    Both = 0;
    if (FirstDamage < Capacity)
        Both = FirstSuccess * SecondSuccess;
    FirstOnly = FirstSuccess * 100 - Both;
    SecondOnly = (100 - FirstSuccess) * SecondSuccess;

    FirstDamage = FMin(FirstDamage, Capacity);
    SecondDamage = FMin(SecondDamage, Capacity);
    CombinedDamage = FMin(FirstDamage + SecondDamage, Capacity);
    KillWeight = 0;
    if (FirstDamage >= Capacity)
        KillWeight += FirstOnly;
    if (SecondDamage >= Capacity)
        KillWeight += SecondOnly;
    if (CombinedDamage >= Capacity)
        KillWeight += Both;
    KillChance = float(KillWeight) / 10000.0;

    ExpectedLoss = (float(FirstOnly) * (FirstDamage - ExtraHealing(Health, Maximum, Shield, FirstDamage, Heal))
        + float(SecondOnly) * (SecondDamage - ExtraHealing(Health, Maximum, Shield, SecondDamage, Heal))
        + float(Both) * (CombinedDamage - ExtraHealing(Health, Maximum, Shield, CombinedDamage, Heal))) / 10000.0;
    return true;
}

/** Spread 3 gives seven equally likely rolls, at most eight values with +1.
 * Spread 4 already needs nine. Also require the raw range to fit a nonnegative int.
 */
static function bool ValidSpreadShot(WeaponDamageValue Part, int Success)
{
    if (Part.Spread < 0 || Part.Spread > 3 || Part.Damage < Part.Spread || Part.Pierce < 0
        || Part.PlusOne < 0 || Part.PlusOne > 100 || Success < 0 || Success > 100)
        return false;
    if (Part.PlusOne > 0)
        return Part.Damage < MaxInt - Part.Spread;
    return Part.Damage <= MaxInt - Part.Spread;
}

/** After ValidSpreadShot, verify raw endpoints before adding the shooter's
 * armor piercing. The shield allowance is a pre-armor damage amount.
 */
static function bool MatchesPreview(const out WeaponDamageValue Part,
    const out WeaponDamageValue Low, const out WeaponDamageValue High, int AllowsShield)
{
    local int Upper;

    Upper = Part.Damage + Part.Spread;
    if (Part.PlusOne > 0)
        ++Upper;
    return Low.Damage == Part.Damage - Part.Spread && High.Damage == Upper && AllowsShield == Upper
        && Low.Pierce == Part.Pierce && High.Pierce == Part.Pierce && Low.Shred == 0 && High.Shred == 0
        && Low.BonusDamageInfo.Length == 0 && High.BonusDamageInfo.Length == 0;
}

/** Replace Outcomes for one validated component. Each base roll contributes
 * 100 - PlusOne to its own value and PlusOne to the next. Armor preserves
 * order, so equal results are adjacent. Total weight is 100 * (2 * Spread + 1).
 */
private static function BuildHitOutcomes(WeaponDamageValue Part, float Armor, out array<DamageWeight> Outcomes)
{
    local int Index, Last, Previous;
    local DamageWeight Roll;

    Outcomes.Length = 0;
    Last = 2 * Part.Spread + 1;
    for (Index = 0; Index <= Last; ++Index)
    {
        Roll.Weight = 0;
        Roll.bMiss = false;
        if (Index < Last)
            Roll.Weight += 100 - Part.PlusOne;
        if (Index > 0)
            Roll.Weight += Part.PlusOne;
        if (Roll.Weight == 0)
            continue;

        Roll.Damage = class'APX_CombatPlanner'.static.PreviewDamageAfterArmor(
            float(Part.Damage - Part.Spread + Index), Armor, float(Part.Pierce), 1);
        Previous = Outcomes.Length - 1;
        if (Previous >= 0 && Outcomes[Previous].Damage == Roll.Damage)
            Outcomes[Previous].Weight += Roll.Weight;
        else
            Outcomes.AddItem(Roll);
    }
}

/** Price a guaranteed heavy hit before its own shred. Withhold kill credit for native falloff. */
static function float HeavyHitValue(WeaponDamageValue Part, const out WeaponDamageValue Low,
    const out WeaponDamageValue High, int AllowsShield, int Pierce, float Armor, float Health, bool bFalloff)
{
    local array<DamageWeight> Outcomes;
    local DamageWeight Roll;
    local float Loss, Kills, Shred, Total;
    local int Upper;

    if (!ValidSpreadShot(Part, 100) || Part.Damage <= Part.Spread || Part.Damage > 1000
        || Armor < 0.0 || Health <= 0.0 || Pierce < 0 || Pierce > 100 || Part.Pierce > 100)
        return -10000.0;
    Upper = Part.Damage + Part.Spread;
    if (Part.PlusOne > 0)
        ++Upper;
    if (Low.Damage != Part.Damage - Part.Spread || High.Damage != Upper || AllowsShield != Upper
        || Low.Pierce != Part.Pierce || High.Pierce != Part.Pierce || Low.Shred != Part.Shred
        || High.Shred != Part.Shred || Low.BonusDamageInfo.Length > 0 || High.BonusDamageInfo.Length > 0)
        return -10000.0;
    Part.Pierce += Pierce;
    BuildHitOutcomes(Part, Armor, Outcomes);
    foreach Outcomes(Roll)
    {
        Total += Roll.Weight;
        Loss += Roll.Weight * FMin(Health, Roll.Damage);
        if (Roll.Damage >= Health)
            Kills += Roll.Weight;
    }
    if (Total <= 0.0)
        return -10000.0;
    if (bFalloff)
        return 4.0 * Loss / Total;
    Shred = FMin(Armor, float(Part.Shred)) * (1.0 - Kills / Total);
    return 8.0 * Loss / Total + 65.0 * Kills / Total + 2.0 * Shred;
}

/** Recover StandardAim's ordered thresholds without rolling. Success may
 * be negative when crit consumes all hits left after graze. XCOM assistance
 * can only convert a miss to ordinary success on that same roll. Writes
 * the three shares only on success. Use a negative chance for missing data.
 */
private static function bool ReadSingleShotShares(const out ShotBreakdown Breakdown,
    int RawChance, int EffectiveChance, out SingleShotTally Tally)
{
    local int Hit, OrdinaryPoints, CritPoints, GrazePoints;

    Hit = Min(100, RawChance);
    if (!HasSingleShotTable(Breakdown) || RawChance < 0 || Breakdown.FinalHitChance != RawChance
        || EffectiveChance < Hit || EffectiveChance > 100 || Breakdown.ResultTable[eHit_Miss] != 100 - Hit)
        return false;
    OrdinaryPoints = Breakdown.ResultTable[eHit_Success];
    CritPoints = Breakdown.ResultTable[eHit_Crit];
    GrazePoints = Breakdown.ResultTable[eHit_Graze];
    if (CritPoints < 0 || GrazePoints < 0 || GrazePoints > Hit || (Hit == 100 && GrazePoints != 0)
        || OrdinaryPoints != Hit - GrazePoints - CritPoints)
        return false;

    Tally.NormalShare = Max(0, OrdinaryPoints) + (EffectiveChance - Hit);
    Tally.CritShare = Min(CritPoints, Hit - GrazePoints);
    Tally.GrazeShare = GrazePoints;
    return true;
}

/** Export raw rolls from an already verified stationary preview. Use
 * unassisted shares here. Only the ordinary and miss shares can later
 * change with the first shooter's observed result.
 */
static function bool ExportConeRolls(APX_ConeVolley Volley, const out ShotBreakdown Breakdown,
    WeaponDamageValue Part, float GrazeMultiplier)
{
    local SingleShotTally Shares;
    local array<DamageWeight> Outcomes;
    local DamageWeight Roll;
    local int Grazed;

    if (Volley == none || !ReadSingleShotShares(Breakdown, Breakdown.FinalHitChance,
        Min(100, Breakdown.FinalHitChance), Shares))
        return false;
    BuildHitOutcomes(Part, 0.0, Outcomes);
    foreach Outcomes(Roll)
    {
        Grazed = int(Roll.Damage);
        Grazed *= GrazeMultiplier;
        Volley.AddHit(int(Roll.Damage), Roll.Weight, Shares.NormalShare, true);
        Volley.AddHit(int(Roll.Damage) + Part.Crit, Roll.Weight, Shares.CritShare, false);
        Volley.AddHit(Grazed, Roll.Weight, Shares.GrazeShare, false);
    }
    return Outcomes.Length > 0;
}

/** Validate one known damage component before constructing any outcomes.
 * The existing distribution stores integer damage as a float, so keep all
 * raw and critical amounts inside its consecutive integer range.
 */
private static function bool ValidSingleShotDamage(const out WeaponDamageValue Part,
    const out WeaponDamageValue Low, const out WeaponDamageValue High, int AllowsShield)
{
    return ValidSpreadShot(Part, 100) && Part.Damage > 0 && Part.Crit >= 0
        && Part.Rupture == 0 && Low.Rupture == 0 && High.Rupture == 0
        && Part.Shred == 0 && Part.BonusDamageInfo.Length == 0
        && MatchesPreview(Part, Low, High, AllowsShield)
        && Part.Pierce <= ExactDamageLimit && Part.Crit <= ExactDamageLimit - High.Damage;
}

/** Count a mutually exclusive outcome against the original defenses. The
 * shield absorbs raw damage. Armor's one-point floor applies before the
 * shield, never a second time to the remainder. Only lost HP can kill.
 */
private static function AddSingleShotDamage(int Damage, int Weight, out SingleShotTally Tally)
{
    local float Loss;

    if (Weight <= 0 || Damage <= 0)
        return;
    Tally.ShieldWeight += FMin(Tally.Shield, float(Damage)) * float(Weight);
    Loss = class'APX_BindMiss'.static.PostShieldDamage(Damage, Tally.Armor, float(Tally.Pierce), Tally.Shield);
    // LastEffectDamage precedes the HP cap. Shield-only damage never qualifies.
    if (Tally.DamageThreshold > 0 && Loss >= float(Tally.DamageThreshold))
        Tally.ThresholdWeight += Weight;
    if (Loss >= Tally.Health)
        Tally.LethalWeight += Weight;
    else if (Tally.HealBudget > 0.0)
        Tally.HealWeight += FMin(Tally.HealBudget, Loss) * float(Weight);
    Tally.LossWeight += FMin(Tally.Health, Loss) * float(Weight);
}

/** Price a validated raw roll, including any +1. Use the same int *= float
 * operation as the SDK. Misses are independent of this distribution.
 */
private static function AddSingleShotRoll(int Damage, int Weight, int CritBonus,
    float GrazeMultiplier, out SingleShotTally Tally)
{
    AddSingleShotDamage(Damage, Weight * Tally.NormalShare, Tally);
    AddSingleShotDamage(Damage + CritBonus, Weight * Tally.CritShare, Tally);
    Damage *= GrazeMultiplier;
    AddSingleShotDamage(Damage, Weight * Tally.GrazeShare, Tally);
}

/** Reject fractional or unknown defenses and amounts outside the exact
 * integer range used by the distribution. A dormant miss has no pierce.
 */
private static function bool ValidShotDefense(float Armor, float Shield, int MissDamage, int MissPierce)
{
    return Armor >= 0.0 && Armor <= ExactDamageLimit && Armor == float(int(Armor))
        && Shield >= 0.0 && Shield <= ExactDamageLimit && Shield == float(int(Shield))
        && MissDamage >= 0 && MissDamage <= ExactDamageLimit && MissPierce >= 0 && MissPierce <= ExactDamageLimit
        && (MissDamage > 0 || MissPierce == 0);
}

/** Add all hit branches and return the sum of raw spread weights, including
 * the +1 split. This is the weight of one percentage point of the aim roll.
 */
private static function int AddShotHits(WeaponDamageValue Part, float GrazeMultiplier, out SingleShotTally Tally)
{
    local array<DamageWeight> Outcomes;
    local DamageWeight Roll;
    local int PointWeight;

    Tally.Pierce = Part.Pierce;
    BuildHitOutcomes(Part, 0.0, Outcomes);
    PointWeight = 0;
    foreach Outcomes(Roll)
    {
        AddSingleShotRoll(int(Roll.Damage), Roll.Weight, Part.Crit, GrazeMultiplier, Tally);
        PointWeight += Roll.Weight;
    }
    return PointWeight;
}

/** Close the tally with a single deterministic miss after aim assistance.
 * Replace the hit's piercing and defenses for this last branch only. No
 * spread, crit, graze or +1 from the hit may carry over to a stock.
 */
private static function AddShotMiss(int MissDamage, int MissPierce, bool bIgnoreMissArmor,
    bool bBypassMissShields, int Weight, out SingleShotTally Tally)
{
    if (MissDamage <= 0 || Weight <= 0)
        return;
    Tally.Pierce = MissPierce;
    if (bIgnoreMissArmor)
        Tally.Armor = 0.0;
    if (bBypassMissShields)
        Tally.Shield = 0.0;
    AddSingleShotDamage(MissDamage, Weight, Tally);
}

/** Price an ordinary, shield-eligible hit and an independently verified
 * miss. The caller confirms the current effects, immunities and aim, with
 * no other damage modifiers. Armor is fixed after shooter piercing only.
 * Pass each component's own pierce and the miss effect's own flags. Use
 * zero for a confirmed harmless miss and negative amounts for unknowns.
 * Returns kill probability (0..1) and expected immediate HP and shield
 * losses, each capped at the original stat. A positive damage threshold
 * also measures the fraction meeting it in this one event, before the HP
 * cap and without assuming prior damage. Failure clears all outputs.
 */
static function bool EstimateProtectedShot(const out ShotBreakdown Breakdown, int RawChance,
    int EffectiveChance, bool bEffectsConfirmed, WeaponDamageValue Part,
    const out WeaponDamageValue Low, const out WeaponDamageValue High, int AllowsShield,
    float Health, float Shield, float Armor, int MissDamage, int MissPierce,
    bool bIgnoreMissArmor, bool bBypassMissShields, float GrazeMultiplier,
    out float KillChance, out float ExpectedLoss, out float ExpectedShieldLoss,
    optional int DamageThreshold, optional out float ThresholdChance,
    optional float HealBudget, optional out float ExpectedHealing)
{
    local SingleShotTally Tally;
    local int PointWeight, TotalWeight;

    KillChance = 0.0;
    ExpectedLoss = 0.0;
    ExpectedShieldLoss = 0.0;
    ThresholdChance = 0.0;
    ExpectedHealing = 0.0;
    Tally.HealBudget = HealBudget;
    if (DamageThreshold < 0 || DamageThreshold > ExactDamageLimit)
        return false;
    if (!bEffectsConfirmed || !(Health > 0.0 && Health <= ExactDamageLimit)
        || !ValidShotDefense(Armor, Shield, MissDamage, MissPierce)
        || !(GrazeMultiplier > 0.0 && GrazeMultiplier <= 1.0)
        || !ValidSingleShotDamage(Part, Low, High, AllowsShield)
        || !ReadSingleShotShares(Breakdown, RawChance, EffectiveChance, Tally))
        return false;

    Tally.Health = Health;
    Tally.DamageThreshold = DamageThreshold;
    Tally.Armor = Armor;
    Tally.Shield = Shield;
    PointWeight = AddShotHits(Part, GrazeMultiplier, Tally);
    if (PointWeight <= 0)
        return false;
    AddShotMiss(MissDamage, MissPierce, bIgnoreMissArmor, bBypassMissShields,
        PointWeight * (100 - EffectiveChance), Tally);
    TotalWeight = PointWeight * 100;
    KillChance = float(Tally.LethalWeight) / float(TotalWeight);
    ThresholdChance = float(Tally.ThresholdWeight) / float(TotalWeight);
    ExpectedLoss = FMin(Health, Tally.LossWeight / float(TotalWeight));
    ExpectedShieldLoss = FMin(Shield, Tally.ShieldWeight / float(TotalWeight));
    ExpectedHealing = Tally.HealWeight / float(TotalWeight);
    return true;
}

/** Preserve the v143 consumer contract. Only a confirmed ordinary shot
 * without shields or miss damage may return a kill fraction and HP loss.
 * Unverified cases clear both outputs and keep the previous ranking.
 */
static function bool EstimateSingleShot(const out ShotBreakdown Breakdown, int RawChance,
    int EffectiveChance, bool bEffectsConfirmed, WeaponDamageValue Part,
    const out WeaponDamageValue Low, const out WeaponDamageValue High, int AllowsShield,
    float Health, float Shield, float Armor, int MissDamage, float GrazeMultiplier,
    out float KillChance, out float ExpectedLoss)
{
    local float UnusedShieldLoss;

    return EstimateProtectedShot(Breakdown, RawChance, EffectiveChance,
        bEffectsConfirmed && Shield == 0.0 && MissDamage == 0, Part, Low, High, AllowsShield,
        Health, Shield, Armor, MissDamage, 0, false, false, GrazeMultiplier,
        KillChance, ExpectedLoss, UnusedShieldLoss);
}

/** EstimateShotPair's contract with one known component per shot and fixed
 * armor. Supply Damage, Spread, PlusOne and total Pierce, or a zero component
 * and 0% for no second shot. Use negative values for unknowns. Only
 * EstimateShotPair applies hit chances. Reject either oversized range
 * before building the pair. Failure clears both outputs.
 */
static function bool EstimateSpreadPair(float Health, float Maximum, float Shield, float Heal, float Armor,
    WeaponDamageValue First, int FirstSuccess, WeaponDamageValue Second, int SecondSuccess,
    out float KillChance, out float ExpectedLoss)
{
    local array<DamageWeight> FirstOutcomes;
    local array<DamageWeight> SecondOutcomes;
    local DamageWeight FirstRoll, SecondRoll;
    local int Weight, TotalWeight;
    local float PairKill, PairLoss, WeightedKills, WeightedLoss;
    local bool bKnown;

    KillChance = 0.0;
    ExpectedLoss = 0.0;
    if (Armor < 0.0 || !ValidSpreadShot(First, FirstSuccess) || !ValidSpreadShot(Second, SecondSuccess))
        return false;

    BuildHitOutcomes(First, Armor, FirstOutcomes);
    BuildHitOutcomes(Second, Armor, SecondOutcomes);
    TotalWeight = 0;
    WeightedKills = 0.0;
    WeightedLoss = 0.0;
    foreach FirstOutcomes(FirstRoll)
    {
        foreach SecondOutcomes(SecondRoll)
        {
            bKnown = EstimateShotPair(Health, Maximum, Shield, Heal, FirstRoll.Damage, FirstSuccess,
                SecondRoll.Damage, SecondSuccess, PairKill, PairLoss);
            if (!bKnown)
                return false;
            Weight = FirstRoll.Weight * SecondRoll.Weight;
            TotalWeight += Weight;
            WeightedKills += float(Weight) * PairKill;
            WeightedLoss += float(Weight) * PairLoss;
        }
    }
    KillChance = WeightedKills / float(TotalWeight);
    ExpectedLoss = WeightedLoss / float(TotalWeight);
    return true;
}

/** Convert a validated opener's hit weights to relative weights including
 * its harmless miss. A certain miss needs no damage preview.
 */
private static function BuildOpeningOutcomes(WeaponDamageValue Part, int Success, float Armor,
    out array<DamageWeight> Outcomes)
{
    local int Index, HitWeight;
    local DamageWeight Miss;

    Outcomes.Length = 0;
    HitWeight = 1;
    if (Success > 0)
    {
        BuildHitOutcomes(Part, Armor, Outcomes);
        if (Success == 100)
            return;
        HitWeight = 0;
        for (Index = 0; Index < Outcomes.Length; ++Index)
        {
            HitWeight += Outcomes[Index].Weight;
            Outcomes[Index].Weight *= Success;
        }
    }
    Miss.Damage = 0.0;
    Miss.Weight = HitWeight * (100 - Success);
    Miss.bMiss = true;
    Outcomes.AddItem(Miss);
}

/** Only the loss and elimination terms of ScoreDamage, for this comparison. */
private static function float FollowUpScore(float Loss, float Kill, float Threat)
{
    return 8.0 * Loss + 65.0 * FClamp(Threat, 0.6, 1.5) * Kill;
}

/** Given B's observed damage to X (zero on miss), compare A's two options
 * on their means. Both start from the original X and include just one tick.
 * A dead X forces Y. Return false if the pair estimate is unavailable.
 */
private static function bool ChooseAfterDamage(float Health, float Maximum, float Shield, float Heal,
    float OpeningDamage, const out array<DamageWeight> FollowUps, int Success,
    float AlternativeKill, float AlternativeLoss, float ThreatX, float ThreatY, out FollowUpOutcome Choice)
{
    local DamageWeight Roll;
    local int TotalWeight;
    local float PairKill, PairLoss, FocusKill, FocusLoss, SplitScore, Share;
    local bool bKnown;

    bKnown = EstimateShotPair(Health, Maximum, Shield, Heal, OpeningDamage, 100, 0.0, 0, PairKill, PairLoss);
    if (!bKnown)
        return false;
    Choice.KillX = PairKill;
    Choice.KillY = AlternativeKill;
    Choice.Loss = PairLoss + AlternativeLoss;
    if (PairKill == 1.0)
        return true;
    // X is alive, so only Y can earn a kill in the split. Sum losses
    // first on both sides to keep equivalent scores tied after rounding.
    SplitScore = FollowUpScore(Choice.Loss, Choice.KillY, ThreatY);

    TotalWeight = 0;
    FocusKill = 0.0;
    FocusLoss = 0.0;
    foreach FollowUps(Roll)
    {
        bKnown = EstimateShotPair(Health, Maximum, Shield, Heal, OpeningDamage, 100,
            Roll.Damage, Success, PairKill, PairLoss);
        if (!bKnown)
            return false;
        TotalWeight += Roll.Weight;
        // Update the weighted mean directly. Identical capped results then
        // stay identical regardless of how many damage rolls produced them.
        Share = float(Roll.Weight) / float(TotalWeight);
        FocusKill += Share * (PairKill - FocusKill);
        FocusLoss += Share * (PairLoss - FocusLoss);
    }
    if (FollowUpScore(FocusLoss, FocusKill, ThreatX) >= SplitScore)
    {
        Choice.KillX = FocusKill;
        Choice.KillY = 0.0;
        Choice.Loss = FocusLoss;
    }
    return true;
}

/** Require a known A shot on X (percent) and a single-shot EstimateSpreadPair
 * result for Y (probability and expected loss) for this outcome of B.
 */
private static function bool ValidFollowUp(WeaponDamageValue Part, int Success, float AlternativeKill, float AlternativeLoss)
{
    return ValidSpreadShot(Part, Success) && AlternativeKill >= 0.0 && AlternativeKill <= 1.0 && AlternativeLoss >= 0.0;
}

/** B shoots X first. Supply A's chances on X and estimates on Y separately
 * after a hit and a harmless miss by B. Damage components and armor stay
 * fixed. Require both variants even at 0% or 100%. Return the two elimination
 * probabilities and total expected shield + HP loss after one heal, or
 * false and three zeros for invalid inputs (negative means unknown).
 */
static function bool EstimateConditionalFollowUp(float Health, float Maximum, float Shield, float Heal, float Armor,
    WeaponDamageValue First, int FirstSuccess, WeaponDamageValue Second,
    int SuccessAfterHit, float AlternativeKillAfterHit, float AlternativeLossAfterHit,
    int SuccessAfterMiss, float AlternativeKillAfterMiss, float AlternativeLossAfterMiss,
    float ThreatX, float ThreatY,
    out float KillX, out float KillY, out float ExpectedLoss)
{
    local array<DamageWeight> Openings;
    local array<DamageWeight> FollowUps;
    local DamageWeight Opening;
    local FollowUpOutcome Choice, Weighted;
    local int TotalWeight, SecondSuccess;
    local float AlternativeKill, AlternativeLoss;

    KillX = 0.0;
    KillY = 0.0;
    ExpectedLoss = 0.0;
    if (Health <= 0.0 || Health > Maximum || Shield < 0.0 || Heal < 0.0 || Armor < 0.0
        || ThreatX < 0.0 || ThreatY < 0.0 || !ValidSpreadShot(First, FirstSuccess)
        || !ValidFollowUp(Second, SuccessAfterHit, AlternativeKillAfterHit, AlternativeLossAfterHit)
        || !ValidFollowUp(Second, SuccessAfterMiss, AlternativeKillAfterMiss, AlternativeLossAfterMiss))
        return false;

    BuildOpeningOutcomes(First, FirstSuccess, Armor, Openings);
    BuildHitOutcomes(Second, Armor, FollowUps);
    TotalWeight = 0;
    Weighted.KillX = 0.0;
    Weighted.KillY = 0.0;
    Weighted.Loss = 0.0;
    foreach Openings(Opening)
    {
        if (Opening.bMiss)
        {
            SecondSuccess = SuccessAfterMiss;
            AlternativeKill = AlternativeKillAfterMiss;
            AlternativeLoss = AlternativeLossAfterMiss;
        }
        else
        {
            SecondSuccess = SuccessAfterHit;
            AlternativeKill = AlternativeKillAfterHit;
            AlternativeLoss = AlternativeLossAfterHit;
        }
        if (!ChooseAfterDamage(Health, Maximum, Shield, Heal, Opening.Damage, FollowUps, SecondSuccess,
            AlternativeKill, AlternativeLoss, ThreatX, ThreatY, Choice))
            return false;
        TotalWeight += Opening.Weight;
        Weighted.KillX += float(Opening.Weight) * Choice.KillX;
        Weighted.KillY += float(Opening.Weight) * Choice.KillY;
        Weighted.Loss += float(Opening.Weight) * Choice.Loss;
    }
    KillX = Weighted.KillX / float(TotalWeight);
    KillY = Weighted.KillY / float(TotalWeight);
    ExpectedLoss = Weighted.Loss / float(TotalWeight);
    return true;
}

/** Use the same A shot percentage on X and single-shot result on Y for
 * every opening outcome. Preserve EstimateConditionalFollowUp's outputs.
 */
static function bool EstimateFollowUpChoice(float Health, float Maximum, float Shield, float Heal, float Armor,
    WeaponDamageValue First, int FirstSuccess, WeaponDamageValue Second, int SecondSuccess,
    float AlternativeKill, float AlternativeLoss, float ThreatX, float ThreatY,
    out float KillX, out float KillY, out float ExpectedLoss)
{
    return EstimateConditionalFollowUp(Health, Maximum, Shield, Heal, Armor, First, FirstSuccess, Second,
        SecondSuccess, AlternativeKill, AlternativeLoss, SecondSuccess, AlternativeKill, AlternativeLoss,
        ThreatX, ThreatY, KillX, KillY, ExpectedLoss);
}

/** Require an ordinary shot ending the actor's current one or two points.
 * The native candidate must already be legal. No changes to the live AP list.
 */
private static function bool EndsOrdinaryTurn(XComGameState_Unit Soldier, XComGameState_Ability Ability)
{
    local X2AbilityTemplate Template;
    local X2AbilityToHitCalc_StandardAim Aim;
    local X2Effect_ApplyWeaponDamage Hit;
    local X2AbilityCost Cost;
    local X2AbilityCost_ActionPoints PointCost;
    local XComGameState_Item Item;
    local bool bSpends;

    if (Soldier == none || Soldier.bRemoved || Soldier.bRemovedFromPlay || !Soldier.IsAlive()
        || Soldier.GetTeam() != eTeam_XCom || Soldier.ActionPoints.Length < 1 || Soldier.ActionPoints.Length > 2
        || Soldier.NumActionPoints('standard') != Soldier.ActionPoints.Length || Soldier.IsConcealed()
        || Ability == none || Ability.bRemoved || Ability.OwnerStateObject.ObjectID != Soldier.ObjectID)
        return false;
    Template = Ability.GetMyTemplate();
    // With two points the nominal price alone does not prove that the
    // action ends. Respect free shots, conditional refunds and retained AP.
    if (Template == none || (Soldier.ActionPoints.Length > 1
        && !class'APX_ShotOffers'.static.EndsAction(Soldier, Ability)))
        return false;
    Hit = class'APX_CombatPlanner'.static.BindSingleHitEffect(Template);
    if (Hit == none || Hit.bIgnoreBaseDamage || Hit.DamageTag != '' || Template.Hostility != eHostility_Offensive
        || Template.AbilityCosts.Length > 8 || (Template.TargetingMethod != none && Template.TargetingMethod.default.ProvidesPath))
        return false;
    Aim = X2AbilityToHitCalc_StandardAim(Template.AbilityToHitCalc);
    Item = Ability.GetSourceWeapon();
    if (Aim == none || Aim.bMeleeAttack || Aim.bReactionFire || Aim.bIndirectFire || Aim.bMultiTargetOnly
        || Item == none || Item.bRemoved || Item.OwnerStateObject.ObjectID != Soldier.ObjectID
        || Item.ObjectID <= 0 || Item.ObjectID != Ability.SourceWeapon.ObjectID)
        return false;
    bSpends = false;
    foreach Template.AbilityCosts(Cost)
    {
        if (Cost == none)
            return false;
        if (Cost.Class == class'X2AbilityCost_Ammo' || Cost.Class == class'X2AbilityCost_Charges')
            continue;
        if (Cost.Class != class'X2AbilityCost_ActionPoints' || bSpends)
            return false;
        PointCost = X2AbilityCost_ActionPoints(Cost);
        if (PointCost.bFreeCost || PointCost.bMoveCost || PointCost.GetPointCost(Ability, Soldier) != 1
            || PointCost.AllowedTypes.Find('standard') == INDEX_NONE)
            return false;
        bSpends = true;
    }
    return bSpends;
}

/** Compare the rejected tick with the class default's named method and
 * stored delegate. Neither equality establishes which receiver runs in game.
 */
private static function string TickDefaultEvidence(X2Effect_Regeneration Regen)
{
    local X2Effect_Regeneration Reference;
    local delegate<X2Effect_Persistent.EffectTicked> MethodBinding, FieldBinding;

    Reference = X2Effect_Regeneration(class'XComEngine'.static.GetClassDefaultObject(class'X2Effect_Regeneration'));
    if (Reference == none || Reference.Class != class'X2Effect_Regeneration')
        return "tick_cdo=unknown tick_default=unknown";
    MethodBinding = Reference.RegenerationTicked;
    FieldBinding = Reference.EffectTickedFn;
    return "tick_cdo=" $ class'APX_CombatPlanner'.static.BindingComparison(
            MethodBinding != none, Regen.EffectTickedFn == MethodBinding)
        @ "tick_default=" $ class'APX_CombatPlanner'.static.BindingComparison(
            FieldBinding != none, Regen.EffectTickedFn == FieldBinding);
}

/**
 * Accept the unbound default form only with an independent, explicitly
 * declared reference to the same inherited function. A delegate bound to
 * the stock default object would read the wrong amount and is excluded.
 * TickGate separately verifies the live recipient, player and schedule.
 */
private static function bool DeclaredRegenTick(X2Effect_Regeneration Regen)
{
    local X2Effect_Regeneration Reference;
    local delegate<X2Effect_Persistent.EffectTicked> Declared, DefaultMethod;

    Declared = class'APX_RegenBinding'.default.DeclaredTick;
    if (Declared == none || Regen.EffectTickedFn != Declared)
        return false;
    Reference = X2Effect_Regeneration(class'XComEngine'.static.GetClassDefaultObject(class'X2Effect_Regeneration'));
    if (Reference == none || Reference.Class != class'X2Effect_Regeneration')
        return false;
    DefaultMethod = Reference.RegenerationTicked;
    return DefaultMethod != none && Declared != DefaultMethod && Reference.EffectTickedFn == Declared;
}

/** Inspect one exact stock-class instance without executing its delegate.
 * Empty means the ordinary callback with a positive HP amount and no
 * additional actions. Otherwise report every check, including simultaneous
 * vetoes. A binding mismatch alone does not identify a custom function.
 */
private static function string TickRejection(X2Effect_Regeneration Regen, bool bTraceBinding)
{
    local delegate<X2Effect_Persistent.EffectTicked> ExpectedTick;
    local string Binding, Detail;
    local int HasEvent;

    ExpectedTick = Regen.RegenerationTicked;
    if (Regen.EffectTickedFn == none)
        Binding = "missing";
    else if (ExpectedTick == none)
        Binding = "unknown";
    else if (Regen.EffectTickedFn != ExpectedTick)
        Binding = "mismatch";
    else
        Binding = "match";
    HasEvent = 0;
    if (Regen.EventToTriggerOnHeal != '')
        HasEvent = 1;
    if ((Binding == "match" || (Binding == "mismatch" && DeclaredRegenTick(Regen)))
        && Regen.ApplyOnTick.Length == 0
        && Regen.TickTriggers.Length == 0 && HasEvent == 0 && Regen.HealAmount > 0)
        return "";
    Detail = "tick_fn=" $ Binding @ "tick_apply=" $ Regen.ApplyOnTick.Length
        @ "tick_triggers=" $ Regen.TickTriggers.Length @ "tick_event=" $ HasEvent
        @ "tick_heal=" $ Regen.HealAmount;
    if (bTraceBinding && Binding == "mismatch")
        Detail = Detail @ TickDefaultEvidence(Regen);
    return Detail;
}

/** Restrict estimates to a self-owned active stock tick at its player's
 * next turn begin. A named cumulative cap depends on private expenditure.
 * Only custom_tick supplies TickDetail. Never assume a counter is unused.
 */
private static function string TickGate(XComGameState_Unit Enemy, XComGameState_Effect EffectState,
    X2Effect_Regeneration Regen, out string TickDetail, bool bTraceBinding)
{
    TickDetail = "";
    if (Regen == none || Regen.Class != class'X2Effect_Regeneration')
        return "custom_effect";
    if (EffectState.ApplyEffectParameters.SourceStateObjectRef.ObjectID != Enemy.ObjectID
        || EffectState.ApplyEffectParameters.TargetStateObjectRef.ObjectID != Enemy.ObjectID
        || Enemy.GetAssociatedPlayerID() <= 0
        || EffectState.ApplyEffectParameters.PlayerStateObjectRef.ObjectID != Enemy.GetAssociatedPlayerID()
        || Enemy.GetTeam() != eTeam_Alien || Enemy.IsMindControlled())
        return "owner_unknown";
    if (Regen.WatchRule != eGameRule_PlayerTurnBegin || Regen.bIgnorePlayerCheckOnTick
        || Regen.bCanTickEveryAction || Regen.bTickWhenApplied || Regen.bRemoveWhenSourceDamaged
        || (!Regen.bInfiniteDuration && EffectState.iTurnsRemaining <= 0))
        return "timing_unknown";
    TickDetail = TickRejection(Regen, bTraceBinding);
    if (TickDetail != "")
        return "custom_tick";
    if (Regen.HealthRegeneratedName != '' && Regen.MaxHealAmount > 0)
        return "tracked_limit";
    return "turn_begin";
}

/** Resolve live target references once. Empty means no observed regeneration.
 * Only turn_begin authorizes Heal in HP. Keep any rejection detail local
 * to this candidate. Only a recording caller requests class references.
 * A before-turn comparison alone can request timing_only. A verified
 * owner and schedule with an unresolved delegate supplies no HP value.
 * Keep scanning for conflicting effects even in this case.
 */
static function string ReadTick(XComGameStateHistory History, XComGameState_Unit Enemy,
    out int Heal, out string TickDetail, optional bool bTraceBinding, optional bool bBeforeTurn)
{
    local StateObjectReference Ref;
    local XComGameState_Effect EffectState;
    local X2Effect_Persistent Effect;
    local X2Effect_Regeneration Regen;
    local string Gate;
    local array<int> Seen;

    Heal = 0;
    TickDetail = "";
    if (Enemy.AffectedByEffects.Length > 64)
        return "effect_limit";
    foreach Enemy.AffectedByEffects(Ref)
    {
        if (Ref.ObjectID <= 0 || Seen.Find(Ref.ObjectID) != INDEX_NONE)
            return "invalid_link";
        Seen.AddItem(Ref.ObjectID);
        EffectState = XComGameState_Effect(History.GetGameStateForObjectID(Ref.ObjectID));
        if (EffectState == none || EffectState.bRemoved || EffectState.ObjectID != Ref.ObjectID)
            return "invalid_link";
        Effect = EffectState.GetX2Effect();
        if (Effect == none)
            return "invalid_link";
        Regen = X2Effect_Regeneration(Effect);
        if (Regen == none)
            continue;
        if (Heal != 0)
            return "multiple_effects";
        Gate = TickGate(Enemy, EffectState, Regen, TickDetail, bTraceBinding);
        if (bBeforeTurn && Gate == "custom_tick" && Regen.EffectTickedFn != none
            && Regen.ApplyOnTick.Length == 0 && Regen.TickTriggers.Length == 0
            && Regen.EventToTriggerOnHeal == '' && Regen.HealAmount > 0
            && (Regen.HealthRegeneratedName == '' || Regen.MaxHealAmount <= 0))
        {
            Heal = -1;
            continue;
        }
        if (Gate != "turn_begin")
            return Gate;
        Heal = Regen.HealAmount;
    }
    if (Heal < 0)
        return "timing_only";
    if (Heal > 0)
        return "turn_begin";
    return "";
}

/** Remember one pre-focus comparison per unit in this controller decision.
 * The row describes a candidate, even when another option eventually wins.
 */
private function Remember(XComGameStateHistory History, XComGameState Frame, int SoldierID, int AbilityID,
    int TargetID, string Gate, string TickDetail, int Heal, float Recovery, float Before, float After)
{
    local ShotObservation Row;
    local int Index;

    if (Rows.Length == 0)
    {
        ObservedHistory = History;
        ObservedFrame = Frame;
    }
    if (ObservedHistory != History || ObservedFrame != Frame)
        return;
    Index = Rows.Find('SoldierID', SoldierID);
    if ((Index == INDEX_NONE && Rows.Length >= 12) || (Index != INDEX_NONE && Rows[Index].Before >= Before))
        return;
    Row.SoldierID = SoldierID;
    Row.AbilityID = AbilityID;
    Row.TargetID = TargetID;
    Row.Before = Before;
    Row.Detail = "unit=" $ SoldierID @ "shot=" $ AbilityID @ "target=" $ TargetID @ "gate=" $ Gate
        @ "base=" $ Before @ "adjusted=" $ After;
    if (Gate == "turn_begin")
        Row.Detail = Row.Detail @ "heal=" $ Heal @ "expected_recovered_hp=" $ Recovery;
    if (Gate == "custom_tick")
        Row.Detail = Row.Detail @ TickDetail;
    if (Index == INDEX_NONE)
        Rows.AddItem(Row);
    else
        Rows[Index] = Row;
}

/** Change only ScoreDamage's HP component, once, before action-specific
 * bonuses. Share this valuation with the existing cost of giving up a shot
 * to move. A stale snapshot, unsupported interaction or priority keeps Base.
 */
static function float AdjustShot(XComGameState_Unit Soldier, XComGameState_Ability Ability,
    XComGameState_Unit Enemy, float Base, float Low, float High, float EffectiveHP,
    int HitChance, int Success, optional APX_RegenerationChoice Review,
    optional APX_ShotOffers VerifiedShot)
{
    local XComGameStateHistory History;
    local XComGameState Frame;
    local int HistoryIndex, Heal;
    local float Health, Maximum, Recovery, Adjusted;
    local string Gate, TickDetail;

    History = `XCOMHISTORY;
    if (History == none || Soldier == none || Soldier.ActionPoints.Length < 1
        || (Soldier.ActionPoints.Length > 1 && VerifiedShot == none)
        || Enemy == none || Enemy.bRemoved || Enemy.bRemovedFromPlay || !Enemy.IsAlive()
        || Enemy.AffectedByEffects.Length == 0 || Base <= 0.0 || HitChance <= 0)
        return Base;
    HistoryIndex = History.GetCurrentHistoryIndex();
    Frame = History.GetGameStateFromHistory(HistoryIndex);
    if (Frame == none || !EndsOrdinaryTurn(Soldier, Ability) || !Soldier.IsEnemyUnit(Enemy)
        || History.GetGameStateForObjectID(Soldier.ObjectID) != Soldier
        || History.GetGameStateForObjectID(Enemy.ObjectID) != Enemy
        || History.GetGameStateForObjectID(Ability.ObjectID) != Ability)
        return Base;
    Gate = ReadTick(History, Enemy, Heal, TickDetail, Review != none);
    if (Gate == "")
        return Base;
    Health = Enemy.GetCurrentStat(eStat_HP);
    Maximum = Enemy.GetMaxStat(eStat_HP);
    if (Gate == "turn_begin" && (Health <= 0.0 || Health > Maximum || EffectiveHP < Health
        || Success < 0 || Success > HitChance || HitChance > 100 || Low < 0.0 || High < Low))
        Gate = "preview_unknown";
    if (Gate == "turn_begin" && class'APX_LastSoldier'.static.PriorityReason(Soldier, false) != "clear")
        Gate = "priority";
    Recovery = 0.0;
    if (Gate == "turn_begin" && VerifiedShot != none)
        Recovery = VerifiedShot.StandardRecovery;
    else if (Gate == "turn_begin")
        Recovery = ExpectedRecovery(Health, Maximum, EffectiveHP - Health, Low, High, Heal, Success);
    if (History != `XCOMHISTORY || History.GetCurrentHistoryIndex() != HistoryIndex
        || History.GetGameStateFromHistory(HistoryIndex) != Frame)
        return Base;
    Adjusted = Base - Recovery * 8.0;
    // Only the kill branch prevents the pre-existing wound from healing.
    // StandardRecovery already prices newly inflicted damage on survivors.
    if (Gate == "turn_begin" && VerifiedShot != none && Maximum > Health)
        Adjusted += 4.0 * FMin(float(Heal), Maximum - Health) * VerifiedShot.StandardKill;
    if (Review != none)
        Review.Remember(History, Frame, Soldier.ObjectID, Ability.ObjectID, Enemy.ObjectID,
            Gate, TickDetail, Heal, Recovery, Base, Adjusted);
    return Adjusted;
}

/** Explain the winner for this same actor before dispatch, including moves.
 * A different epoch, missing candidate or unrelated actor yields no marker.
 */
function string Describe(int HistoryIndex, XComGameState_Unit Soldier, const out AvailableAction Action,
    int TargetIndex, bool bMove, bool bArea, float Score)
{
    local int Index, TargetID;
    local string Detail, Choice;

    if (Soldier == none || ObservedHistory == none || ObservedHistory != `XCOMHISTORY
        || ObservedHistory.GetCurrentHistoryIndex() != HistoryIndex
        || ObservedHistory.GetGameStateFromHistory(HistoryIndex) != ObservedFrame)
        return "";
    Index = Rows.Find('SoldierID', Soldier.ObjectID);
    if (Index == INDEX_NONE)
        return "";
    Detail = Rows[Index].Detail @ "history=" $ HistoryIndex @ "winner_score=" $ Score;
    if (bMove)
        return Detail @ "selected=move";
    if (bArea)
        return Detail @ "selected=area";
    TargetID = 0;
    if (TargetIndex >= 0 && TargetIndex < Action.AvailableTargets.Length)
        TargetID = Action.AvailableTargets[TargetIndex].PrimaryTarget.ObjectID;
    Choice = "other_action";
    if (Rows[Index].AbilityID == Action.AbilityObjectRef.ObjectID && Rows[Index].TargetID == TargetID)
        Choice = "shot";
    return Detail @ "selected=" $ Choice @ "winner_ability=" $ Action.AbilityObjectRef.ObjectID
        @ "winner_target=" $ TargetID;
}
