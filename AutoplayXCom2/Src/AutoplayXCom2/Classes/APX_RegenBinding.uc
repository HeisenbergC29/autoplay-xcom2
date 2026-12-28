/**
 * Independent default-property reference to the inherited SDK method.
 * This abstract class is never instantiated, attached or invoked. Its own
 * slot is distinct from the possibly changed stock delegate property.
 */
class APX_RegenBinding extends X2Effect_Regeneration abstract;

var delegate<X2Effect_Persistent.EffectTicked> DeclaredTick;

defaultproperties
{
    DeclaredTick=RegenerationTicked
}
