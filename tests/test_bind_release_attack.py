"""#169: actual current-effect reader and ordinary legal attack competition.

Controlled native history, cache and shot/damage previews, not WOTC execution.
No private reports, damage RNG, effect callbacks or AP mutation.
"""
import re
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock

from test_live_unit_stats import UCArray, UnitFixture
from test_routine_contact_budget_v55 import CLASSES, compile_fragment
from test_ui_gating import function_body
from uc_math import load_uc_function

COMBAT=CLASSES/"APX_CombatPlanner.uc"
CONTROLLER=CLASSES/"APX_Controller.uc"


def ref(oid):
    """Native object reference fixture."""
    return NS(ObjectID=oid)


def effect_template(cls, name="", **overrides):
    """Explicit native class identity and declaration, independent of ability names."""
    fields=dict(Class=cls,EffectName=name,bApplyOnHit=True,bApplyOnMiss=False,bAppliesDamage=False,
                ApplyChanceFn=None,ApplyChance=0,MinStatContestResult=0,MaxStatContestResult=0,
                bIgnoreArmor=False,IsExplosiveDamage=lambda:False,
                IsA=lambda kind:cls==kind)
    fields.update(overrides)
    return NS(**fields)


def effect_state(oid, template, source=10, target=2, ability=101):
    """Current active link, with the same native refs in each list."""
    return NS(ObjectID=oid,bRemoved=False,GetX2Effect=lambda:template,
              ApplyEffectParameters=NS(SourceStateObjectRef=ref(source),
                  TargetStateObjectRef=ref(target),AbilityStateObjectRef=ref(ability)))


def ability_template(effects):
    """Stock normal single-target declaration, not a template-name allowlist."""
    return NS(AbilityTargetStyle=effect_template("X2AbilityTarget_Single"),
              AbilityMultiTargetStyle=None,AbilityMultiTargetEffects=UCArray(),
              AbilityToHitCalc=NS(Class="X2AbilityToHitCalc_StandardAim",bMeleeAttack=False,
                                     bReactionFire=False,bIndirectFire=False,bMultiTargetOnly=False),
              DamagePreviewFn=None,bUseThrownGrenadeEffects=False,bUseLaunchedGrenadeEffects=False,
              AbilityTargetEffects=UCArray(effects),TargetingMethod=None)


def adapt_attack_contact_outputs(scan):
    """Translate the stock path and shared budget out parameters in action fixtures."""
    scan=scan.replace(
        "if (!HasRequiredMeleePath(UnitState, TargetUnit, AbilityTemplate,\n"
        "                        VisibleEnemies, MeleePenalty, AttackTile, MeleePath))",
        "bPath,MeleePenalty,AttackTile,MeleePath = HasRequiredMeleePath("
        "UnitState,TargetUnit,AbilityTemplate,VisibleEnemies); if (!bPath)")
    scan=scan.replace("CandidateScore = ScoreObjectiveAttack(","CandidateScore, AttackTile = ScoreObjectiveAttack(")
    scan=scan.replace("--MeleeContactChecks;", "MeleeContactChecks -= 1;")
    scan=scan.replace("AdditionalMeleeGroupID = class'APX_ContactEnvelope'.static.FindAdditionalMeleeContact(",
        "AdditionalMeleeGroupID,RemainingContactDetectors,RemainingContactTiles,RemainingContactLOS,MeleeContactEvidence = "
        "class'APX_ContactEnvelope'.static.FindAdditionalMeleeContact(")
    scan=scan.replace("CandidateScore = ScoreAttack(","CandidateScore, KillChance, BindMissChance, AttackGate = ScoreAttackWithGate(")
    scan=scan.replace("KillChance, BindMissChance, RegenReview, DirectShots, CivilianDelay, AttackGate);","RegenReview, DirectShots, CivilianDelay);")
    scan=scan.replace("new class'APX_ShotOffers'", "NewDirectShots()")
    scan=scan.replace("ContactPenalty = ScoreLanding(","ContactPenalty, Detail = ScoreLanding(")
    return scan.replace("ContactPenalty = ScoreAdditionalMeleeRisk(","ContactPenalty, Detail = ScoreAdditionalMeleeRisk(")


class BindReleaseTests(unittest.TestCase):
    """Current native effect states and one actual attack scan."""

    def setUp(self):
        """Install two local units, two visible enemies and stock-like effect links."""
        self.source=COMBAT.read_text(encoding="utf-8-sig")
        self.objects={}
        self.index=42
        for oid,owner,team in ((1,1,"XCom"),(2,1,"XCom"),(10,9,"Alien"),(11,9,"Alien")):
            unit=UnitFixture(oid,"RenamedUnit",owner,team)
            unit.AppliedEffects=UCArray()
            unit.IsAbleToAct=lambda:True
            unit.IsMindControlled=lambda:False
            unit.IsFriendlyUnit=lambda other,t=team:other.GetTeam()==t
            unit.GetMyTemplateName=lambda:"RenamedUnit"
            unit.GetReference=lambda uid=oid:ref(uid)
            unit.ControllingPlayer=ref(owner)
            unit.TileLocation=0
            unit.GetRupturedValue=lambda:0
            unit.GetArmorMitigationForUnitFlag=Mock(return_value=1)
            unit.IsBleedingOut=lambda:False
            unit.IsPoisoned=lambda:False
            self.objects[oid]=unit
        self.attacker,self.victim,self.enemy,self.other=[self.objects[i] for i in (1,2,10,11)]
        self.enemy.stats["eStat_HP"]=10
        self.other.stats["eStat_HP"]=10
        self.victim.stats["eStat_HP"]=2
        self.victim.IsAbleToAct=lambda:False
        self.frame=object()
        self.redirectors=UCArray()
        self.item_manager=None
        self.history=NS(GetGameStateFromHistory=lambda _:self.frame,
                        GetGameStateForObjectID=Mock(side_effect=self.objects.get),
                        GetCurrentHistoryIndex=lambda:self.index)
        self.rules=NS(GetLocalClientPlayerObjectID=lambda:1)
        self.sustain=effect_template("X2Effect_ViperBindSustained","CustomSustain",
            FragileAmount=1,SustainedAbilityName="RenamedSustainAbility",
            EffectsToRemoveFromTarget=UCArray(["BoundStatus"]))
        self.bound=effect_template("X2Effect_PersistentStatChange","BoundStatus",
            EffectAddedFn=Mock(side_effect=AssertionError("never execute bound callback")),
            EffectRemovedFn=Mock(side_effect=AssertionError("never remove effect")),
            m_aStatChanges=UCArray([NS(StatType="eStat_Mobility",
                                     ModOp="MODOP_PostMultiplication",StatAmount=0.0)]))
        self.objects[101]=NS(ObjectID=101,OwnerStateObject=ref(10),
                             GetMyTemplateName=lambda:"RenamedBindAbility")
        self.objects[200]=effect_state(200,self.sustain)
        self.objects[201]=effect_state(201,self.bound)
        self.enemy.AppliedEffects[:]=[ref(200),ref(201)]
        self.victim.AffectedByEffects[:]=[ref(201),ref(200)]
        self.hit=effect_template("X2Effect_Shredder",bAppliesDamage=True)
        self.miss=effect_template("X2Effect_ApplyWeaponDamage",bApplyOnHit=False,
                                  bAppliesDamage=True)
        self.tpl=ability_template([effect_template("X2Effect_HoloTarget"),self.hit,self.miss,
                                   effect_template("X2Effect_Knockback"),
                                   effect_template("X2Effect_Persistent")])
        self.ability=NS(ObjectID=120,OwnerStateObject=ref(1),GetMyTemplate=lambda:self.tpl,
                        GetMyTemplateName=lambda:"RenamedShot",
                        GetShotBreakdown=self.shot_preview,GetDamagePreview=self.damage_preview)
        self.objects[120]=self.ability
        self.visible=UCArray([ref(10),ref(11)])
        self.defaults=NS(MinimumHitChance=1,AttackAbilities=UCArray(["RenamedShot"]),
                         HealAbilities=UCArray(["MedikitHeal"]),StabilizeAbilities=UCArray(["Stabilize"]),
                         OverwatchAbilities=UCArray(["Overwatch"]),
                         EmergencyHealthFraction=0.25)
        self.targets=UCArray([NS(PrimaryTarget=ref(10),AdditionalTargets=UCArray()),
                              NS(PrimaryTarget=ref(11),AdditionalTargets=UCArray())])
        self.actions=UCArray([NS(AbilityObjectRef=ref(120),AvailableTargets=self.targets,
                                  AvailableCode="AA_Success",bInputTriggered=True,bFreeAim=False)])
        self.preview={10:(2,2,0,70,10),11:(4,4,0,70,10)}
        self.env=dict(XCOMHISTORY=self.history,TACTICALRULES=self.rules,ExplosionSnapshot=None,
                      ScoreLanding=lambda *args: (0.0,args[-1]),
                      XComGameState_Unit=lambda x:x,XComGameState_Effect=lambda x:x,
                      XComGameState_Ability=lambda x:x,X2Effect_PersistentStatChange=lambda x:x,
                      X2Effect_ViperBindSustained=lambda x:x,
                      X2Effect_ApplyWeaponDamage=lambda x:x if x.Class in
                          ("X2Effect_ApplyWeaponDamage","X2Effect_Shredder") else None,
                      X2AbilityMultiTarget_BurstFire=lambda x:x,
                      X2AbilityToHitCalc_StandardAim=lambda x:x,
                      eTeam_XCom="XCom",eStat_HP="eStat_HP",eStat_ShieldHP="eStat_ShieldHP",
                      eStat_Mobility="eStat_Mobility",MODOP_PostMultiplication="MODOP_PostMultiplication",
                      eHit_Success="success",eHit_Crit="crit",eHit_Graze="graze",eHit_Miss="miss",INDEX_NONE=-1,
                      eStat_ArmorPiercing="eStat_ArmorPiercing",RedirectorsConfig=self.redirectors,
                      ItemTemplateManager=lambda:self.item_manager,X2WeaponTemplate=lambda x:x,
                      X2AmmoTemplate=lambda x:x,eInvSlot_Unknown="unknown",
                      Equipped=lambda slot:slot not in ("backpack","loot"),
                      X2WeaponUpgradeTemplate=lambda x:x,
                      NativeClasses={name:name for name in (
                          "X2Effect_PersistentStatChange","X2Effect_ViperBindSustained",
                          "X2AbilityTarget_Single","X2Effect_ApplyWeaponDamage","X2Effect_Shredder",
                          "X2Effect_HoloTarget","X2Effect_Knockback","X2Effect_Persistent",
                          "X2AbilityToHitCalc_StandardAim")},
                      BoundStatusName="BoundStatus",default=self.defaults,
                      Max=max,Min=min,FMax=max,FMin=min,Clamp=self.clamp,FClamp=self.clamp,
                      EnemyKnowledge=NS(TargetThreat=lambda _:1,AttackTargetThreat=lambda _:1,SoloPressure=lambda *_:0,HasMeleeCounter=lambda _:False),
                      GetKnownSourceBenefits=lambda *args:(0,0),
                      WasControlledByPlayerBeforeEffect=lambda *_:False,
                      ReadCache=lambda _:NS(AvailableActions=self.actions),
                      # No current equipment or aim inputs in the legacy attack fixture.
                      NewDirectShots=lambda:NS(BeginStandard=lambda *_:None, PriceStandard=lambda *_:False,
                                               StandardFields="", StandardItemID=0, StandardItem=None, Frame=None,
                                               StandardRaw=0, StandardMin=0, StandardMax=0),
                      ReadVisible=lambda:UCArray(self.visible),
                      MakeAction=lambda:NS(AbilityObjectRef=ref(0),AvailableTargets=UCArray()),
                      ScoreObjectiveAttack=lambda *args:(-10000,args[-1]),
                      Focus=NS(Qualifies=lambda *_:True,LegalShotFocusBonus=lambda *_:0,FocusAttackBonus=lambda *_:0,
                               ContactRelayScore=lambda score,*_:score),
                      XComGameState_Destructible=lambda _:None,
                      Economy=NS(ScoreWithRetainedAttack=lambda unit,ability,score,*_:(score,0,0,0)),
                      Medical=NS(HasRemovableEffect=lambda *_:False,PreserveLastTreatment=lambda a,t,value,n:value, ScoreUsefulHealing=lambda score,*_:score),
                      Civilian=NS(CivilianAttackScore=load_uc_function(
                          COMBAT.with_name("APX_CivilianRescueKnowledge.uc"), "CivilianAttackScore"),
                          IsNearRescueCivilian=lambda *_:False))
        for name in ("PreviewDamageAfterArmor","EstimatedKillChance","BoundedKillThreat","ScoreDamage",
                     "BurstKillChance","ScoreSourceBenefits"):
            self.env[name]=load_uc_function(COMBAT,name)
        miss_source=(CLASSES/"APX_BindMiss.uc").read_text(encoding="utf-8-sig")
        for name,params in re.findall(r"\bfunction\s+\w+\s+(\w+)\s*\(([^)]*)\)\s*\{",miss_source):
            arguments=",".join(part.split()[-1] for part in params.split(","))
            if name in ("StockItem", "StockSource"):
                arguments += "=False"
            body=function_body(miss_source,name).replace(
                "class'X2AbilityTemplateManager'.default.AffectingEffectRedirectors","RedirectorsConfig")
            body=body.replace("class'X2TacticalGameRulesetDataStructures'.static.InventorySlotIsEquipped","Equipped")
            if name in ("InstalledDamage", "StockSource"):
                body=re.sub(r"if \(!ResolveInstalled\(([^;]+?), (Match|Stock)\)\)",
                            r"Known, \2 = ResolveInstalled(\1, \2); if (!Known)", "Match = none;" + body)
            if name == "ReadStock":
                body=re.sub(r"if \(StockSource\((.*?)\) == none\)",
                            r"Item, Match = StockSource(\1); if (Item == none)", "Match = none;" + body)
            if name in ("ResolveInstalled", "ReadStock", "StockSource"):
                output = "Match" if name == "ResolveInstalled" else "Stock"
                body=re.sub(r"return ([^;]+);", r"return (\1, " + output + ");", body)
            self.bind(name,arguments,body)
        for name,args in (
                ("BindReleaseBonus","Threshold,MinDamage,Armor,Pierce,Shield,FullHitChance,QualifiedMissChance=0"),
                ("ReadBindLink","History,EffectID"),
                ("IsActiveBindChild","EffectTemplate"),
                ("HasActiveBindChild","History,Enemy,Victim,SustainState"),
                ("ReadBindReleaseThreshold","Attacker,Enemy"),
                ("BindSingleHitEffect","Template"),
                ("IsStasisComparisonShot","Template"),
                ("ScoreBindReleaseAttack","Attacker,Enemy,Ability,Target,Breakdown,HitChance,MinDamage,Armor,VerifiedShot=None"),
                ("AbilityIgnoresArmor","AbilityTemplate"),
                ("IsReclaimableControlledSquadmate","SourceUnit,TargetUnit"),
                ("IsVisibleHostile","SourceUnit,TargetUnit,VisibleEnemies"),
                ("AdditionalTargetsAreSafe","SourceUnit,Target,VisibleEnemies"),
                ("ScoreMedical","SourceUnit,TargetUnit,bStabilize")):
            self.bind(name,args)
        body=function_body(self.source,"ScoreAttack")
        body=body.replace("class'APX_RegenerationChoice'.static.","Regeneration.")
        self.env["Regeneration"]=NS(AdjustShot=Mock(side_effect=AssertionError("unexpected regeneration read")))
        body=body.replace("RawChance = Ability.GetShotBreakdown(Target, Breakdown);",
                          "RawChance, Breakdown = Ability.GetShotBreakdown(Target);")
        body=body.replace("Ability.GetDamagePreview(Target.PrimaryTarget, MinDamage, MaxDamage, AllowsShield);",
                          "MinDamage, MaxDamage, AllowsShield = Ability.GetDamagePreview(Target.PrimaryTarget);")
        body=body.replace("GetKnownSourceBenefits(SourceUnit, TargetUnit, ReleasedAllies, LinkedEnemies);",
                          "ReleasedAllies, LinkedEnemies = GetKnownSourceBenefits(SourceUnit, TargetUnit);")
        body=body.replace("Result += ScoreBindReleaseAttack(", "{ ReleaseBonus, BindMissChance = ScoreBindReleaseAttack(")
        body=body.replace("MinDamage, RawArmor, BindMissChance, VerifiedShot);",
                          "MinDamage, RawArmor, VerifiedShot); Result += ReleaseBonus; }")
        body=re.sub(r"return ([^;]+);",r"return (\1, KillChance, BindMissChance, AttackGate);",body)
        score=self.bind("ScoreAttackWithGate","Ability,Target,TargetUnit,bNativeBindRelease=False,"
                        "CivilianMargin=-1,bFinalCivilianThreat=False,bNearCivilian=False,RegenReview=None,DirectShots=None,CivilianDelay=None",body)
        self.env["ScoreAttackWithEvidence"]=lambda *args,**kwargs:score(*args,**kwargs)[:3]
        self.env["ScoreAttackWithKill"]=lambda *args,**kwargs:score(*args,**kwargs)[:2]
        self.env["ScoreAttack"]=lambda *args,**kwargs:score(*args,**kwargs)[0]
        # Native stationary single-target route gate, stopping before any moving-melee search.
        body=function_body(self.source,"HasRequiredMeleePath")
        end=body.index("if (AbilityTemplate.AbilityTargetStyle == none")
        body=body[:end]+"return false;"
        body=body.replace("return false;","return (false,RiskPenalty,0,ValidatedMeleePath);").replace(
            "return true;","return (true,RiskPenalty,AttackTile,ValidatedMeleePath);")
        body="ValidatedMeleePath = UCArray();"+body
        self.bind("HasRequiredMeleePath","SourceUnit,TargetState,AbilityTemplate,VisibleEnemies",body)

    @staticmethod
    def clamp(v,lo,hi):
        """Native numeric clamp."""
        return max(lo,min(hi,v))

    def bind(self,name,args,body=None):
        """Adapt known syntax and out-boundaries, never duplicate the scoring rule."""
        if body is None:
            body=function_body(self.source,name)
        if name=="ScoreBindReleaseAttack":
            body=body.replace("class'APX_BindMiss'.static.","")
            body=re.sub(r"return ([^;]+);",r"return (\1, BindMissChance);",body)
        body=body.replace("for (Index = 0; Index < Bound.m_aStatChanges.Length; ++Index)",
                          "for Index in range(Bound.m_aStatChanges.Length)")
        body=body.replace("for (Index = 0; Index < Candidate.AvailableTargets.Length; ++Index)",
                          "for Index in range(Candidate.AvailableTargets.Length)")
        for cls in ("X2Effect_Shredder","X2Effect_HoloTarget","X2Effect_Knockback",
                    "X2Effect_Persistent","X2AbilityToHitCalc_StandardAim"):
            body=body.replace("class'"+cls+"'","NativeClasses['"+cls+"']")
        for cls,alias in (("APX_RevealedFocus","Focus"),("APX_BerserkerFocus","Focus"),
                          ("APX_MedicalApproach","Medical"),("APX_ActionEconomy","Economy"),
                          ("APX_MissionPlanner","Mission"),("APX_CivilianRescueKnowledge","Civilian")):
            body=body.replace("class'"+cls+"'.static.",alias+".")
        self.env[name]=compile_fragment(name,args,body,self.env)
        return self.env[name]

    def shot_preview(self,target):
        """Explicit native UI hit table including grazes; no roll."""
        _,_,_,hit,graze=self.preview[target.PrimaryTarget.ObjectID]
        return hit,NS(FinalHitChance=hit,ResultTable={"success":hit-graze,"crit":0,"graze":graze,"miss":100-hit})

    def damage_preview(self,target):
        """Native raw damage range, not a damage execution."""
        low,high,pierce,_,_=self.preview[target.ObjectID]
        return NS(Damage=low,Pierce=pierce),NS(Damage=high,Pierce=pierce),1

    def threshold(self):
        """Read the actual production link reader."""
        return self.env["ReadBindReleaseThreshold"](self.attacker,self.enemy)

    def bonus(self):
        """Execute real single-hit consumer on current native preview values."""
        hit,table=self.shot_preview(self.targets[0])
        low,_,_=self.damage_preview(ref(10))
        return self.env["ScoreBindReleaseAttack"](self.attacker,self.enemy,self.ability,
                self.targets[0],table,hit,low,self.enemy.GetArmorMitigationForUnitFlag())[0]

    def choose(self, include_defense=False, **contact):
        """Actual ChooseAction native scan, attack and medical branches.

        The optional #396 fixture supplies native self and support branches.
        Faceoff is outside this scan. Other native reads are explicit.
        """
        body=function_body(self.source,"ChooseAction")
        prefix=body[:body.index("if (AbilityName == 'Faceoff')")]
        prefix=prefix.replace("Action = EmptyAction;",
                              "EmptyAction = MakeAction(); bFound = false; "
                              "bReadReadyExplosionBounds = false; ReadyExplosionBounds = UCArray(); "
                              "Action = EmptyAction;",1)
        prefix=prefix.replace("if (!\x60TACTICALRULES.GetGameRulesCache_Unit(UnitState.GetReference(), UnitCache))",
                              "UnitCache = ReadCache(UnitState); if (UnitCache == none)")
        prefix=prefix.replace("class'X2TacticalVisibilityHelpers'.static.GetAllVisibleEnemiesForPlayer(\n        UnitState.ControllingPlayer.ObjectID, VisibleEnemies);","VisibleEnemies = ReadVisible();")
        start=body.index("if (AbilityTemplate.AbilityMultiTargetStyle != none")
        if "NativeSkill" in self.env:
            branch=body[body.index("if (AbilityName == 'ChainShot'"):start]
            branch=branch.replace("Index = class'APX_NativeSkill'.static.BestSlot(",
                                  "Index,CandidateScore = NativeSkill.BestSlot(")
            prefix+=branch.replace("ContactHistoryIndex, HunkerRecorder, CandidateScore);",
                                   "ContactHistoryIndex, HunkerRecorder);")
        end=body.index("else if (default.SupportAbilities.Find",start)
        scan=body[start:end]
        if include_defense:
            support = body[end:body.index("else if (IsSupportedRevival", end)]
            own = body[body.rindex("else", 0, body.index("SelfIndex = FindSelfTarget")):
                       body.rindex("}", 0, body.index("if (bFound && CivilianDelay"))]
            scan += support + own
            scan = scan.replace("class'APX_AidTiming'.static.ReadContacts(", "ReadContacts(")
            scan = scan.replace("class'APX_AidExposure'.static.Capture(", "Capture(")
            scan = scan.replace("Index = BestSupportTarget(", "Index, CandidateScore = BestSupportTarget(")
            scan = scan.replace("CandidateScore = ScoreSelfAction(",
                                "CandidateScore, iConditionalCandidate = ScoreSelfAction(")
            prefix = "iConditionalCandidate = 0; CandidateScore = 0;" + prefix
        scan=adapt_attack_contact_outputs(scan)
        scan=scan.replace("CandidateScore = class'APX_ActionEconomy'.static.ScoreWithRetainedAttack(",
                          "CandidateScore, FollowUpAbilityID, FollowUpTargetID, RetainedAttackValue = Economy.ScoreWithRetainedAttack(")
        # #166 may merge first; its conditional reload is disabled in this
        # fixture and ordinary output state is initialized but not consumed.
        run=self.bind("ChooseActionFixture",
            "UnitState,bRoutineReloadPolicy=False,bSquadOverwatchSafe=True,bRecentContact=False,"
            "BerserkerFocusTargetID=0,bBerserkerOpeningContact=False,RangedFocusTargetID=0,"
            "bNativeBerserkerStrikeOnly=False,MeleeContactChecks=0,ContactUnits=None,ObservedContactUnits=None,ContactHistoryIndex=0,"
            "RemainingContactDetectors=0,RemainingContactTiles=0,RemainingContactLOS=0,"
            "CivilianMargin=-1,FinalCivilianThreatID=0,RescueCivilianTiles=(),VerifiedPatrolGroupID=0,TargetReview=None,RegenReview=None,"
            "StandingShots=None,SharedPulls=None,AidReview=None,HunkerRecorder=None,CivilianDelay=None",
            ("FollowUpAbilityID = 0; FollowUpTargetID = 0; RetainedAttackValue = 0;"+prefix+scan+
             "}" + body[body.index("if (bFound && CivilianDelay"):body.index('if (StasisEvidence != "")')] +
             "return (bFound,Action,TargetIndex,Score,MeleeContactEvidence);").replace(
                "return false;","return (false,Action,TargetIndex,Score,MeleeContactEvidence);"))
        result=run(self.attacker, **contact)
        self.last_contact_evidence=result[4]
        return result[:4]

    def test_numeric_threshold_hit_chance_and_shield(self):
        """A nonlethal full hit earns at most 40, never a guaranteed release."""
        score=self.env["BindReleaseBonus"]
        self.assertAlmostEqual(24,score(1,2,1,0,0,60))
        self.assertEqual(0,score(2,2,1,0,0,60))
        self.assertEqual(40,score(2,2,1,1,0,100))
        for args in ((0,2,1,0,0,60),(1,0,0,0,0,60),(1,1,1,0,0,60),
                     (1,2,-1,0,0,60),(1,2,1,-1,0,60),(1,2,1,0,1,60),
                     (1,2,1,0,-1,60),(1,2,1,0,0,0)):
            self.assertEqual(0,score(*args),args)

    def test_current_link_threshold_not_names_or_ap(self):
        """Read actual active state and positive instance threshold only."""
        self.assertEqual(1,self.threshold())
        self.sustain.FragileAmount=3
        self.assertEqual(3,self.threshold())
        self.assertEqual(0,self.bonus())
        self.sustain.FragileAmount=1
        self.assertAlmostEqual(24,self.bonus())
        self.sustain.SustainedAbilityName="AnotherCustomName"
        self.assertAlmostEqual(24,self.bonus())
        self.bound.EffectAddedFn.assert_not_called()
        self.bound.EffectRemovedFn.assert_not_called()
        self.assertFalse(self.victim.IsAbleToAct())
        self.assertEqual([201,200],[x.ObjectID for x in self.victim.AffectedByEffects])

    def test_current_link_rejects_mismatches_and_duplicates(self):
        """No current support from wrong, incomplete, duplicate or derived state."""
        for case in ("missing","removed","wrong_source","wrong_target","wrong_ability",
                     "missing_applying_ability","foreign_ability","no_child","child_not_applied",
                     "no_sustain","child_other_class","child_same_name","derived_sustain",
                     "same_name_sustain","same_name_extra_sustain","duplicate_child","duplicate_sustain","no_cleanup",
                     "bad_mobility","no_callback","zero_threshold","foreign_victim","dead_victim","civilian_victim",
                     "stale_enemy","too_many_source","too_many_victim","history_change"):
            with self.subTest(case=case):
                self.setUp()
                if case=="missing": del self.objects[200]
                elif case=="removed": self.objects[200].bRemoved=True
                elif case=="wrong_source": self.objects[200].ApplyEffectParameters.SourceStateObjectRef=ref(11)
                elif case=="wrong_target": self.objects[200].ApplyEffectParameters.TargetStateObjectRef=ref(1)
                elif case=="wrong_ability": self.objects[201].ApplyEffectParameters.AbilityStateObjectRef=ref(999)
                elif case=="missing_applying_ability": del self.objects[101]
                elif case=="foreign_ability": self.objects[101].OwnerStateObject=ref(11)
                elif case=="no_child": self.victim.AffectedByEffects[:]=[ref(200)]
                elif case=="child_not_applied": self.enemy.AppliedEffects[:]=[ref(200)]
                elif case=="no_sustain": self.victim.AffectedByEffects[:]=[ref(201)]
                elif case=="child_other_class": self.bound.Class="DerivedStatChange"
                elif case=="child_same_name": self.bound.Class="OtherPersistent"
                elif case=="derived_sustain": self.sustain.Class="DerivedSustain"
                elif case=="same_name_sustain": self.sustain.Class="OtherPersistent"; self.sustain.IsA=lambda _:False
                elif case=="same_name_extra_sustain":
                    self.objects[202]=effect_state(202,effect_template("OtherPersistent","CustomSustain"))
                    self.victim.AffectedByEffects.append(ref(202))
                elif case=="duplicate_child": self.victim.AffectedByEffects.append(ref(201))
                elif case=="duplicate_sustain": self.enemy.AppliedEffects.append(ref(200))
                elif case=="no_cleanup": self.sustain.EffectsToRemoveFromTarget.clear()
                elif case=="bad_mobility": self.bound.m_aStatChanges[0].StatAmount=1
                elif case=="no_callback": self.bound.EffectRemovedFn=None
                elif case=="zero_threshold": self.sustain.FragileAmount=0
                elif case=="foreign_victim": self.victim.GetAssociatedPlayerID=lambda:9
                elif case=="dead_victim": self.victim.IsAlive=lambda:False
                elif case=="civilian_victim": self.victim.IsCivilian=lambda:True
                elif case=="stale_enemy": self.objects[10]=NS()
                elif case=="too_many_source": self.enemy.AppliedEffects[:]=[ref(200)]*65
                elif case=="too_many_victim": self.victim.AffectedByEffects[:]=[ref(201)]*65
                elif case=="history_change": self.history.GetCurrentHistoryIndex=Mock(side_effect=[42,43])
                self.assertEqual(0,self.threshold())

    def test_exact_native_single_hit_mechanism(self):
        """Stock rifle and pistol shapes pass; unknown or combined damage does not."""
        read=self.env["BindSingleHitEffect"]
        self.assertIs(self.hit,read(self.tpl))
        self.hit.Class="X2Effect_ApplyWeaponDamage"
        self.assertIs(self.hit,read(self.tpl))
        for case in ("multi","extra_target_effects","custom_preview","unknown_damage","unknown_other",
                     "two_hit_effects","miss_only","explosive","custom_aim","cursor","chance_fn",
                     "chance","contest","null","over_budget"):
            with self.subTest(case=case):
                self.setUp()
                read=self.env["BindSingleHitEffect"]
                if case=="multi": self.tpl.AbilityMultiTargetStyle=object()
                elif case=="extra_target_effects": self.tpl.AbilityMultiTargetEffects.append(self.hit)
                elif case=="custom_preview": self.tpl.DamagePreviewFn=object()
                elif case=="unknown_damage": self.hit.Class="CustomDamage"
                elif case=="unknown_other": self.tpl.AbilityTargetEffects.append(effect_template("CustomEffect"))
                elif case=="two_hit_effects": self.tpl.AbilityTargetEffects.append(self.hit)
                elif case=="miss_only": self.hit.bApplyOnHit=False
                elif case=="explosive": self.hit.IsExplosiveDamage=lambda:True
                elif case=="custom_aim": self.tpl.AbilityToHitCalc.Class="CustomAim"
                elif case=="cursor": self.tpl.AbilityTargetStyle.Class="X2AbilityTarget_Cursor"
                elif case=="chance_fn": self.hit.ApplyChanceFn=Mock()
                elif case=="chance": self.hit.ApplyChance=50
                elif case=="contest": self.hit.MinStatContestResult=1
                elif case=="null": self.tpl.AbilityTargetEffects.append(None)
                elif case=="over_budget": self.tpl.AbilityTargetEffects[:]=[self.hit]*33
                self.assertIsNone(read(self.tpl))

    def test_actual_armor_pierce_shield_and_full_hit(self):
        """Use raw armor and native full-hit table; never include a graze."""
        self.assertAlmostEqual(24,self.bonus())
        self.enemy.stats["eStat_ShieldHP"]=1
        self.assertEqual(0,self.bonus())
        self.enemy.stats["eStat_ShieldHP"]=0
        self.enemy.GetArmorMitigationForUnitFlag.return_value=2
        self.assertEqual(0,self.bonus())
        self.preview[10]=(2,2,1,70,10)
        self.assertAlmostEqual(24,self.bonus())
        self.preview[10]=(2,2,1,70,70)
        self.assertEqual(0,self.bonus())
        self.preview[10]=(2,2,0,70,10)
        self.hit.bIgnoreArmor=True
        self.assertAlmostEqual(24,self.bonus())
        self.enemy.GetRupturedValue=lambda:1
        self.assertEqual(0,self.bonus())

    def test_e2e_two_legal_targets_and_native_urgent_help(self):
        """Actual native attack ranking chooses release utility only while supported."""
        ordinary=self.env["ScoreAttack"]
        self.assertLess(ordinary(self.ability,self.targets[0],self.enemy),
                        ordinary(self.ability,self.targets[1],self.other))
        self.assertGreater(ordinary(self.ability,self.targets[0],self.enemy,True),
                           ordinary(self.ability,self.targets[1],self.other,True))
        for reversed_order in (False,True):
            if reversed_order: self.targets.reverse()
            found,action,target_index,score=self.choose()
            self.assertTrue(found)
            self.assertEqual(10,action.AvailableTargets[target_index].PrimaryTarget.ObjectID)
        self.enemy.stats["eStat_ShieldHP"]=1
        found,action,target_index,score=self.choose()
        self.assertEqual(11,action.AvailableTargets[target_index].PrimaryTarget.ObjectID)
        self.enemy.stats["eStat_ShieldHP"]=0
        self.sustain.FragileAmount=2
        self.assertEqual(11,self.choose()[1].AvailableTargets[self.choose()[2]].PrimaryTarget.ObjectID)
        self.sustain.FragileAmount=1
        self.visible[:]=[ref(11)]
        found,action,target_index,score=self.choose()
        self.assertEqual(11,action.AvailableTargets[target_index].PrimaryTarget.ObjectID)
        self.visible[:]=[ref(10),ref(11)]
        self.actions[0].AvailableCode="AA_CannotAfford_ActionPoints"
        self.assertFalse(self.choose()[0])
        self.actions[0].AvailableCode="AA_Success"
        self.victim.IsBleedingOut=lambda:True
        self.objects[125]=NS(ObjectID=125,OwnerStateObject=ref(1),
                            GetMyTemplateName=lambda:"Stabilize",GetMyTemplate=lambda:self.tpl)
        self.actions.append(NS(AbilityObjectRef=ref(125),bInputTriggered=True,bFreeAim=False,
            AvailableCode="AA_Success",AvailableTargets=UCArray([NS(PrimaryTarget=ref(2),
            AdditionalTargets=UCArray())])))
        self.assertEqual((125,400),(self.choose()[1].AbilityObjectRef.ObjectID,self.choose()[3]))
        # Fresh state after removal: no promised release, subsequent ordinary ranking.
        self.actions.pop()
        self.victim.IsBleedingOut=lambda:False
        self.enemy.AppliedEffects.clear()
        self.victim.AffectedByEffects.clear()
        found,action,target_index,score=self.choose()
        self.assertEqual(11,action.AvailableTargets[target_index].PrimaryTarget.ObjectID)

    def test_e2e_separate_native_actions_and_controller_retry(self):
        """Both actual cache entries compete, selected action still needs controller gate."""
        self.objects[121]=NS(ObjectID=121,OwnerStateObject=ref(1),
            GetMyTemplate=lambda:self.tpl,GetMyTemplateName=lambda:"AnotherShot",
            GetShotBreakdown=self.shot_preview,GetDamagePreview=self.damage_preview)
        self.defaults.AttackAbilities.append("AnotherShot")
        self.actions[0].AvailableTargets=UCArray([self.targets[0]])
        self.actions.append(NS(AbilityObjectRef=ref(121),AvailableCode="AA_Success",
                               bInputTriggered=True,bFreeAim=False,AvailableTargets=UCArray([self.targets[1]])))
        controller=CONTROLLER.read_text(encoding="utf-8-sig")
        body=function_body(controller,"CanUseAction")
        body=body.replace("class'APX_CombatPlanner'.default.","CombatDefaults.")
        body=body.replace("class'APX_MissionPlanner'.static.","Mission.")
        body=body.replace("for (Index = 0; Index < ActionUses.Length; ++Index)",
                          "for Index in range(ActionUses.Length)")
        used=UCArray()
        env=dict(self.env,ActionUses=used,MaxSameActionPerTurn=1,bSquadOverwatchSafe=True,
                 CombatDefaults=self.defaults,Mission=NS(IsRequiredSweepEvacuationBlocked=lambda _:False))
        gate=compile_fragment("CanUseAction","UnitState,Action,TargetIndex","TargetID = 0;"+body,env)
        for reverse in (False,True):
            if reverse:
                self.actions.reverse()
            found,action,target_index,score=self.choose()
            self.assertTrue(found)
            self.assertEqual(120,action.AbilityObjectRef.ObjectID)
            self.assertTrue(gate(self.attacker,action,target_index))
            used.append(NS(UnitID=1,AbilityID=120,TargetID=10,Count=1))
            self.assertFalse(gate(self.attacker,action,target_index))
            used.clear()
            self.sustain.FragileAmount=2
            found,action,target_index,score=self.choose()
            self.assertEqual(121,action.AbilityObjectRef.ObjectID)
            self.assertTrue(gate(self.attacker,action,target_index))
            self.sustain.FragileAmount=1

    def test_source_single_native_consumer_and_no_mutation(self):
        """Only native scan opts in; existing dispatch and source-kill utility stay."""
        choose=function_body(self.source,"ChooseAction")
        native_score = "ScoreAttack(Ability, Candidate.AvailableTargets[Index], TargetUnit, true,"
        self.assertEqual(1, choose.count(native_score))
        self.assertLess(choose.index("IsVisibleHostile("), choose.index(native_score))
        score=function_body(self.source,"ScoreAttack")
        self.assertIn("bNativeBindRelease && Result > -1000.0",score)
        for name in ("ReadBindReleaseThreshold","ScoreBindReleaseAttack","HasActiveBindChild"):
            body=function_body(self.source,name)
            self.assertNotRegex(body,r"(?i)ActivateAbility|SubmitGameState|RemoveEffect\(|SYNC_RAND|ActionPoints\s*=")
        make=function_body(CONTROLLER.read_text(encoding="utf-8-sig"),"MakeDecision")
        self.assertIn("CanUseAction(UnitState, Candidate, TargetIndex)",make)


if __name__=="__main__":
    unittest.main()
