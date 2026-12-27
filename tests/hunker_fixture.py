"""Adapt the Hunker offer to the native attack and regeneration decision fixture."""
import re
from types import FunctionType, SimpleNamespace as NS
from unittest.mock import Mock

import test_pull_geometry_v148 as geo
from test_hunker_observation import calculation
from test_live_unit_stats import UCArray
from test_routine_contact_budget_v55 import compile_fragment
from test_ui_gating import CLASSES, function_body

SOURCE = (CLASSES / 'APX_HunkerDefense.uc').read_text()
FIELDS = ('Snapshot,Frame,bLimited,bCapture,bDefense,bDodge,bBypass,bUnknown,DefenseBonus,DodgeBonus,'
          'Sources,bCheckedGraze,bAllowsGraze')
ref = geo.orders.ref


def guard(f):
    """Compile the real UC reader with a private instance and the existing snapshot implementation."""
    state = NS(**dict.fromkeys(FIELDS.split(','), 0))
    env = vars(state)
    env.update(f.env, Geometry=geo.geometry(f.world, f.history, f.rules), eStat_Defense='defense',
               eStat_Dodge='dodge', eHostility_Offensive='offensive', MODOP_Addition='add', string=str,
               Sources='', UCArray=UCArray, X2AbilityToHitCalc_StatCheck_UnitVsUnit=lambda roll: roll,
               X2AbilityTarget_Single=lambda style: style if style == 'single' else None)
    defaults = {'ReadDirect': 'Sight=none;', 'ReadBonuses': 'Stance=none;', 'ReadAttack': 'Template=none;'}
    for name, params in re.findall(r'\bfunction\s+(?:\w+\s+)?(\w+)\s*\(([^)]*)\)\s*\{', SOURCE, re.S):
        body = function_body(SOURCE, name).replace("class'APX_PullGeometry'.static.", 'Geometry.')
        body = re.sub(r"class'(X2AbilityToHitCalc_\w+)'", r"'\1'", body)
        body = body.replace('for (Index = 0; Index < Stance.m_aStatChanges.Length; ++Index)',
                            'for Index in range(Stance.m_aStatChanges.Length)')
        args = ','.join(v.split()[-1] for v in params.split(',') if v.strip())
        fn = compile_fragment(name, args, 'global ' + FIELDS + ';' + defaults.get(name, '') + body, env)
        env[name] = FunctionType(fn.__code__, env)
    return state


def attack(f, enemy, uid, kind='StandardAim', **flags):
    """Install one offensive roll independently of the source's native readiness."""
    template = calculation(kind, **flags)
    template.AbilityTargetStyle = 'single'
    template.AbilityMultiTargetStyle = None
    template.bIsPassive = False
    f.objects[uid] = NS(ObjectID=uid, OwnerStateObject=ref(enemy.ObjectID), SourceWeapon=ref(0),
                        bRemoved=False, GetMyTemplate=lambda: template, GetSourceWeapon=Mock(return_value=None))
    enemy.Abilities.AddItem(ref(uid))
    return template


def install(f):
    """Give the self offer stock Defense and Dodge and the ranged enemy a direct shot."""
    f.world = NS(NumRebuilds=0)
    f.rules.GetCachedUnitActionPlayerRef = lambda: ref(1)
    f.env['ReadCache'] = lambda _: NS(AvailableActions=f.actions, UnitObjectRef=ref(1), LastUpdateHistoryIndex=f.index)
    f.rules.VisibilityMgr = NS(GetVisibilityInfo=Mock(return_value=True))
    f.attacker.CanDodge = Mock(return_value=True)
    for enemy in (f.enemy, f.other):
        enemy.IsConcealed = Mock(return_value=False)
        enemy.GetSoldierClassTemplate = Mock(return_value=None)
        enemy.Abilities = UCArray()
    changes = UCArray(NS(StatType=k, ModOp='add', StatAmount=v) for k, v in [('defense', 30), ('dodge', 50)])
    f.stance = NS(Class='X2Effect_PersistentStatChange', EffectName='HunkerDown', TargetConditions=UCArray(),
                  bApplyOnHit=True, ApplyChanceFn=None, ApplyChance=0, m_aStatChanges=changes)
    f.objects[130].bRemoved = False
    f.objects[130].GetMyTemplate = lambda: NS(AbilityMultiTargetStyle=None, AbilityTargetEffects=UCArray([f.stance]))
    f.incoming = attack(f, f.other, 230)
