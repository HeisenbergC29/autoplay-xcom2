"""Run native skill methods on the shared combat, offer and equipment fixtures."""
from copy import copy
from decision_flow import dispatch_stage
import re
from types import SimpleNamespace as NS
from unittest.mock import Mock

import test_combat_checks as checks
from test_bind_release_attack import CLASSES, ref
from test_live_unit_stats import UCArray
from test_routine_contact_budget_v55 import compile_fragment
from test_ui_gating import function_body


SOURCE = (CLASSES / 'APX_NativeSkill.uc').read_text(encoding='utf-8-sig')


def adapt(name, body):
    """Translate native structures and out parameters without implementing scoring in Python."""
    body = body.replace("class'APX_CombatPlanner'.static.", "").replace("class'APX_CombatPlanner'.default.", "default.")
    body = body.replace("class'X2TacticalGameRulesetDataStructures'.static.InventorySlotIsEquipped", "Equipped")
    body = body.replace("class'X2AbilityToHitCalc_StandardAim'", "'X2AbilityToHitCalc_StandardAim'")
    body = body.replace("for (Damage = First.Low; Damage <= First.High; ++Damage)",
                        "for Damage in range(First.Low,First.High+1)")
    body = body.replace("for (Slot = 0; Slot < Order.AvailableTargets.Length; ++Slot)",
                        "for Slot in range(Order.AvailableTargets.Length)")
    body = body.replace("Raw = Ability.GetShotBreakdown(Target, Breakdown);",
                        "Raw,Breakdown = Ability.GetShotBreakdown(Target);")
    body = body.replace("Ability.NormalDamagePreview(Target.PrimaryTarget, Low, High, AllowsShield);",
                        "Low,High,AllowsShield = Ability.NormalDamagePreview(Target.PrimaryTarget);")
    body = body.replace("class'APX_AidTiming'.static.", "").replace("class'X2Effect_Suppression'.default.", "PenaltyConfig.")
    body = body.replace("class'X2AbilityToHitCalc_RollStat'", "'X2AbilityToHitCalc_RollStat'")
    body = body.replace("class'X2AbilityToHitCalc_StatCheck_UnitVsUnit'", "'X2AbilityToHitCalc_StatCheck_UnitVsUnit'")
    body = body.replace("class'X2AbilityTemplateManager'.default.DisorientedName", "'Disoriented'")
    body = body.replace("new class'APX_EnvironmentTarget'", "NewGuard()")
    body = body.replace("Chance = Ability.GetShotBreakdown(Target, Breakdown);",
                        "Chance,Breakdown = Ability.GetShotBreakdown(Target);")
    if name == 'BestSlot':
        body = re.sub(r'return ([^;]+);', r'return (\1,BestScore);', body)
    if name == 'RefreshOrder':
        body = re.sub(r'class.*?GetAllVisibleEnemiesForPlayer\([^;]+;', 'Visible=ReadVisible();', body)
        body = 'Count=0; Cache=NS();' + body
        body = re.sub(r'return ([^;]+);', r'return (\1,Order);', body)
    if name == 'ChainValue':
        body = 'Kill=0; Loss=0; ExtraAmmo=0;' + body
    if name == 'ScoreChain':
        body = 'First=NS(); Second=NS();' + body
    return body


class SkillFixture:
    """Supply stock direct input and a linked, non-player activation on the same weapon."""

    def __init__(self, revision=173):
        """Use real combat scoring, legality and logging. Supply only native engine boundaries."""
        self.case = c = checks.CombatChecks()
        c.revision = revision
        c.setUp()
        self.f = f = c.f
        self.unit, self.first, self.order = f.attacker, f.ability, f.actions[0]
        self.gun = f.objects[50] = c.gear.objects[50]
        self.gun.Ammo = 2
        self.weapon = NS(BonusWeaponEffects=UCArray())
        self.gun.GetMyTemplate = lambda: self.weapon
        self.gun.GetLoadedAmmoTemplate = lambda *_: None
        f.ability.GetMyTemplateName = lambda: 'ChainShot'
        f.ability.GetSourceWeapon = lambda: self.gun
        f.ability.CanActivateAbility = Mock(return_value='AA_Success')
        f.ability.NormalDamagePreview = f.damage_preview
        f.tpl.AbilityTriggers = UCArray(['player'])
        f.tpl.PostActivationEvents = UCArray(['ChainShot2'])
        f.tpl.CheckTargetConditions = Mock(return_value='AA_Success')
        self.link = f.objects[121] = copy(f.ability)
        self.link.ObjectID = 121
        self.link.GetMyTemplateName = lambda: 'ChainShot2'
        self.listener = NS(ListenerData=NS(EventID='ChainShot2'))
        self.second = copy(f.tpl)
        self.second.AbilityTriggers = UCArray([self.listener])
        self.link.GetMyTemplate = lambda: self.second
        self.unit.Abilities = UCArray([ref(120), ref(121)])
        self.unit.FindAbility = lambda name: ref(121)
        self.cache = c.gear.fx.cache
        f.rules.GetCachedUnitActionPlayerRef = lambda: ref(1)
        f.rules.GetGameRulesCache_Unit = self.read_cache
        f.env['ReadCache'] = lambda _: self.cache
        f.env['EnemyKnowledge'].HasPlayerInputTrigger = lambda tpl: 'player' in tpl.AbilityTriggers
        f.env.update(NS=NS, eHostility_Offensive='offensive', X2AbilityTrigger_EventListener=lambda x:x,
                     Equipped=lambda slot:slot in ('eInvSlot_PrimaryWeapon','eInvSlot_SecondaryWeapon'))
        self.budget = Mock(return_value=True)
        self.current = Mock(return_value=True)
        self.stop = Mock()
        self.rejected = None
        self.skill = f.env['NativeSkill'] = NS()
        aim = (CLASSES / 'APX_AidTiming.uc').read_text(encoding='utf-8-sig')
        f.env.update(X2Effect_ReserveActionPoints=lambda x:x, X2Effect_Suppression=lambda x:x,
                     PenaltyConfig=NS(SoldierTargetAimPenalty=-50, EffectName='Suppression'))
        f.env['AimMode'] = compile_fragment('AimMode', 'Template', adapt('AimMode', function_body(aim, 'AimMode')), f.env)
        f.env.update(X2Effect_ApplyDirectionalWorldDamage=lambda x:x, NewGuard=lambda: self.guard)
        f.env.update(X2Effect_Persistent=lambda x:x, X2Effect_MindControl=lambda x:x if x.Class=='control' else None,
                     X2Effect_Panicked=lambda x:x if x.Class=='panic' else None, X2Effect_RemoveEffects=lambda x:x if x.Class=='clear' else None,
                     X2Condition_AbilityProperty=lambda x:x, X2AbilityCost_ActionPoints=lambda x:x,
                     X2AbilityToHitCalc_StatCheck_UnitVsUnit=lambda x:x, eStat_PsiOffense='psi', eStat_Will='will')
        self.bind()
        c.gear.fx.observe(self.unit, 0)
        f.preview = {10:(4,4,0,80,0), 11:(5,5,0,80,0)}

    def bind(self):
        """Compile real UC in declaration order, with static methods using the same history."""
        for name, params in re.findall(r'function\s+\w+\s+(\w+)\(([^)]*)\)', SOURCE):
            args = ','.join(part.split()[-1] for part in params.split(',') if part.strip())
            if name == 'BestSlot':
                args += '=0'
            self.skill.__dict__[name] = compile_fragment(name, args, adapt(name, function_body(SOURCE, name)),
                                                        dict(self.f.env, **vars(self.skill)))

    def read_cache(self, actor, cache):
        """Return the last committed player offer list, independently of the selected slot."""
        vars(cache).update(vars(self.cache))
        return actor.ObjectID == self.unit.ObjectID

    def choose(self):
        """Read the real combat scan with a current history and availability recorder."""
        return self.case.scan()[0]

    def refresh(self, slot=0):
        """Confirm the native slot again immediately before dispatch."""
        return self.skill.RefreshOrder(self.unit, self.first, self.order, slot, self.f.index)[0]

    def dispatch(self, slot, **activation):
        """Execute the controller's final recheck with a substitute for sending to WOTC."""
        code = (CLASSES / 'APX_Controller.uc').read_text(encoding='utf-8-sig')
        validation = dispatch_stage(code, 'RefreshSelectedAbility', True)
        body = validation[validation.index('if (Ability == none'):]
        body = body.replace("class'APX_NativeSkill'.static.RefreshOrder", "Refresh")
        body = body.replace("class'APX_DoorCrossing'.static.", "DoorCrossing.")
        body = body.replace('"ability_id=" $ OwnedAbilityID', '"ability_id=" + str(OwnedAbilityID)')
        body = body.replace("RejectedSkillFrame", "Case.rejected")
        env = dict(BestUnit=self.unit, BestAction=self.order, Ability=self.first, BestTargetIndex=slot,
                   Case=self, DetonationCaptureFrame=self.f.frame, MissionRecorder=None, StatusNoPlan='no_plan',
                   bPreparingRun=False,bGrappling=False,INDEX_NONE=-1,ScreenTargetID=0,
                   StopWithStatus=self.stop, OwnedAbilityID=self.first.ObjectID,
                   FocusHistoryIndex=self.f.index, PlayerRef=ref(1), bArea=False, FMax=max, DecisionInterval=0.2,
                   Refresh=lambda *args: self.skill.RefreshOrder(*args)[0], CanUseAction=self.budget,
                   CurrentFireDecision=self.current)
        env.update(activation)
        return compile_fragment('Dispatch', '', body + 'return BestAction.AbilityObjectRef.ObjectID;', env)()

    def receipt(self, slot, score, outcome):
        """Send a chosen receipt to the real emitter and supply a resolved native context."""
        target = self.order.AvailableTargets[slot].PrimaryTarget.ObjectID if slot >= 0 else 0
        env = self.case.env
        env.update(Breakdown=NS(), AllowsShield=0)
        if target:
            self.case.gear.objects[target] = self.f.objects[target]
        self.first.GetShotBreakdown = lambda row, table: self.f.shot_preview(row)[0]
        self.first.GetDamagePreview = lambda *_: None
        env['PrepareChosenAction'](self.unit, self.order, slot, score)
        env['ChosenAction'](self.unit, self.order, slot, score, True)
        env['Emit']('result', f'|source=1|source_scope=friendly|turn=4|history=44|ability={self.first.GetMyTemplateName()}'
                    f'|ability_id=120|target={target}|hit={outcome}|interruption=eInterruptionStatus_None')
