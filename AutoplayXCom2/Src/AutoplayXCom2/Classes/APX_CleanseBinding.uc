/**
 * Independent default-property reference to the inherited SDK method.
 * This abstract class is never instantiated, attached or invoked. Its own
 * slot is distinct from the possibly changed stock delegate property.
 */
class APX_CleanseBinding extends X2Effect_RemoveEffectsByDamageType abstract;

var delegate<X2Effect.ApplyChanceCheck> DeclaredCheck;

defaultproperties
{
    DeclaredCheck=DamageTypesRelevant
}
