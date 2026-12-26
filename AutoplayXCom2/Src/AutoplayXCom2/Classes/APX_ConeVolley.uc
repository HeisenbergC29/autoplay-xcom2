/** A stationary slot from this decision only. Enumerate outcomes of two
 * real offers without changing history, rolling dice or queuing a reply.
 */
class APX_ConeVolley extends Object
    dependson(X2GameRuleset, XComGameState_Ability);

/** One weighted SDK outcome. Raw damage spends shields before armor.
 * Penetrating is the amount reaching HP against an unshielded target.
 */
struct Impact
{
    var int Damage, Share, Weight;
    var float Penetrating;
    var bool bMiss, bOrdinary, bBypass;
};

/** Conditional mean after a specific opening result. Fatal is the share
 * still exposed to a potentially lethal pair of ordinary melee hits.
 */
struct Exposure
{
    var float Fatal, Loss, Net;
};

var XComGameState_Unit Actor, Enemy;
var XComGameState_Ability Ability;
var XComGameState_Item SourceItem;
var AvailableAction Action;
var int Slot, ItemID;
var float Value;
var int Raw, Chance, AfterHit, AfterMiss, Heal, HitPierce;
var float Health, Maximum, Shield, Armor;
var int Remaining;
var bool bUnknownNet;
var private array<Impact> Outcomes;
var private int PointWeight;
var privatewrite float Fatal, Loss, Net;

/** Preserve an ordinary roll even at zero share. Aim assistance can
 * convert a miss into that roll, never into a crit or graze.
 */
function AddHit(int Amount, int Weight, int Share, bool bOrdinary)
{
    local Impact Roll;

    if (!bOrdinary && Share <= 0)
        return;
    if (bOrdinary)
        PointWeight += Weight;
    Roll.Damage = Amount;
    Roll.Weight = Weight;
    Roll.Share = Share;
    Roll.bOrdinary = bOrdinary;
    Roll.Penetrating = class'APX_BindMiss'.static.PostShieldDamage(Amount, Armor, HitPierce, 0.0);
    Outcomes.AddItem(Roll);
}

/** Append the entire miss channel once, including a zero-damage miss.
 * A stock can independently ignore armor and bypass shields.
 */
function AddMiss(int Amount, int Pierce, bool bIgnoreArmor, bool bBypass)
{
    local Impact Roll;
    local float Protection;

    if (!bIgnoreArmor)
        Protection = Armor;
    Roll.Damage = Amount;
    Roll.Penetrating = class'APX_BindMiss'.static.PostShieldDamage(Amount, Protection, Pierce, 0.0);
    Roll.Weight = PointWeight;
    Roll.bBypass = bBypass;
    Roll.bMiss = true;
    Outcomes.AddItem(Roll);
}

/** Joint probability of a damage roll and one disjoint aim outcome. */
private function float Probability(const out Impact Roll, int Effective)
{
    local int Share;

    Share = Roll.Share;
    if (Roll.bOrdinary)
        Share += Effective - Raw;
    if (Roll.bMiss)
        Share = 100 - Effective;
    return float(Roll.Weight * Share) / float(100 * PointWeight);
}

/** Apply one outcome to local copies of the currently remaining defenses. */
private static function ApplyRoll(const out Impact Roll, out float HP, out float Protection)
{
    local float Block;

    if (!Roll.bBypass)
    {
        Block = FMin(Protection, float(Roll.Damage));
        Protection -= Block;
    }
    HP = FMax(0.0, HP - FMax(0.0, Roll.Penetrating - Block));
}

/** Compute durable damage once, after the last shot at this enemy.
 * Existing wounds can heal even without a shot. The dead get no tick.
 */
private function float Durable(float HP, float Protection)
{
    if (bUnknownNet)
        return 0.0;
    return Shield - Protection + Health - HP
        - class'APX_RegenerationChoice'.static.ExtraHealing(Health, Maximum, 0.0, Health - HP, Heal);
}

/** Prefer a lower chance of lethal exposure, then less ordinary injury.
 * Durable damage breaks reply ties without rewarding a future roll.
 */
static function bool Better(float FatalA, float LossA, float NetA, float FatalB, float LossB, float NetB)
{
    if (Abs(FatalA - FatalB) > 0.00001)
        return FatalA < FatalB;
    if (Abs(LossA - LossB) > 0.0001)
        return LossA < LossB;
    return NetA > NetB + 0.0001;
}

/** Add a weighted conditional result after both aim and damage are known
 * for this branch. Each contact contributes at most one ordinary hit.
 */
private static function Accumulate(out Exposure Total, float Weight, int Life, float Risk, float Damage)
{
    if (Risk >= float(Life))
        Total.Fatal += Weight;
    Total.Loss += Weight * Risk;
    Total.Net += Weight * Damage;
}

/** Evaluate one legal reply against the same target or the other attacker.
 * For a split, the first target's result has already been resolved. Risk
 * after a second elimination is zero only when both attackers died.
 */
private function Exposure Reply(int Effective, int Life, float HP, float Protection,
    float PriorDamage, int IfAlive, int IfDead)
{
    local Impact Roll;
    local Exposure Total;
    local float Weight, Left, Guard;
    local int Risk;

    foreach Outcomes(Roll)
    {
        Weight = Probability(Roll, Effective);
        if (Weight <= 0.0)
            continue;
        Left = HP;
        Guard = Protection;
        ApplyRoll(Roll, Left, Guard);
        Risk = IfAlive;
        if (Left <= 0.0)
            Risk = IfDead;
        Accumulate(Total, Weight, Life, Risk, PriorDamage + Durable(Left, Guard));
    }
    return Total;
}

/** A hit resets the streak. Only an eligible miss increments it.
 * A shielded hit remains a hit and a damaging miss remains a miss.
 */
private function int NextChance(APX_ConeVolley NextShot, bool bMiss)
{
    if (!bMiss)
        return NextShot.AfterHit;
    if (Raw >= class'X2AbilityToHitCalc_StandardAim'.default.ReasonableShotMinimumToEnableAimAssist)
        return NextShot.AfterMiss;
    return NextShot.Chance;
}

/** Choose a reply after observing the first result. Compare conditional
 * means, never the best result of two still-unseen rolls.
 */
private function Exposure Respond(const out Impact Roll, int Life, APX_ConeVolley Same, APX_ConeVolley Other)
{
    local float HP, Protection, Damage;
    local int IfAlive, IfDead;
    local Exposure Best, Split;

    HP = Health;
    Protection = Shield;
    ApplyRoll(Roll, HP, Protection);
    Damage = Durable(HP, Protection);
    IfAlive = Life;
    if (HP <= 0.0)
        IfAlive = Remaining;
    Accumulate(Best, 1.0, Life, IfAlive, Damage);
    if (Same != none && HP > 0.0)
        Best = Same.Reply(NextChance(Same, Roll.bMiss), Life, HP, Protection, 0.0, Life, Remaining);
    if (Other != none)
    {
        if (HP > 0.0)
            IfDead = Other.Remaining;
        Split = Other.Reply(NextChance(Other, Roll.bMiss), Life, Other.Health, Other.Shield, Damage, IfAlive, IfDead);
        if (Better(Split.Fatal, Split.Loss, Split.Net, Best.Fatal, Best.Loss, Best.Net))
            Best = Split;
    }
    return Best;
}

/** Price a real opening and its possible replies using the current
 * two-source threshold. With no second actor, reprice the new single
 * shots alone. Return false on a missing or inconsistent offer.
 */
function bool Evaluate(int Life, APX_ConeVolley Same, APX_ConeVolley Other)
{
    local Impact Roll;
    local Exposure Choice;
    local float Weight, Sum;

    if (Life <= 0 || PointWeight <= 0)
        return false;
    if (Same != none && (Same.PointWeight <= 0 || Same.Enemy != Enemy || Same.Actor == Actor
        || Same.Health != Health || Same.Maximum != Maximum || Same.Shield != Shield || Same.Heal != Heal))
        return false;
    if (Other != none && (Other.PointWeight <= 0 || Other.Enemy == Enemy || Other.Actor == Actor
        || (Same != none && Other.Actor != Same.Actor)))
        return false;
    Fatal = 0.0;
    Loss = 0.0;
    Net = 0.0;
    foreach Outcomes(Roll)
    {
        Weight = Probability(Roll, Chance);
        if (Weight <= 0.0)
            continue;
        Choice = Respond(Roll, Life, Same, Other);
        Fatal += Weight * Choice.Fatal;
        Loss += Weight * Choice.Loss;
        Net += Weight * Choice.Net;
        Sum += Weight;
    }
    if (bUnknownNet)
        Net = -1.0;
    return Abs(Sum - 1.0) < 0.0001;
}
