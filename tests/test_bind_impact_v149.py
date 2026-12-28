"""#528. Execute immediate Bind impact, movement pricing, dispatch guards and report recovery."""
import os
from pathlib import Path
import re
from types import FunctionType, SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

import test_pull_control_facts as pull
import test_pull_geometry_v148 as prior
from test_live_unit_stats import UCArray
from test_routine_contact_budget_v55 import compile_fragment
from test_ui_gating import CLASSES, function_body

SOURCE = (CLASSES / "APX_BindImpact.uc").read_text()
FIELDS = re.findall(r"var int ([^;]+);", SOURCE)
ref = prior.orders.ref


def row(**values):
    """Initialize a fresh UC sample, including fields left zero on immunity."""
    return NS(**({field.strip():0 for group in FIELDS for field in group.split(",")} | values))


def bind_methods(t):
    """Run the actual UC methods with native effects, cache and out parameter adapters."""
    native = dict(t.scene.facts.uc["NativeClasses"], X2Condition_UnitValue=NS(Name="X2Condition_UnitValue"))
    squad = compile_fragment("IsLocalSoldier", "UnitState,PlayerID",
        function_body((CLASSES/"APX_SquadPlanner.uc").read_text(), "IsLocalSoldier"), dict(eTeam_XCom="XCOM"))
    damage = compile_fragment("PostShieldDamage", "Minimum,Armor,Pierce,Shield",
        function_body((CLASSES/"APX_BindMiss.uc").read_text(), "PostShieldDamage"), dict(FMin=min,FMax=max))
    env = dict(NativeClasses=native, Max=max, UCArray=UCArray, NS=NS, INDEX_NONE=-1,
               XCOMHISTORY=t.f.h, TACTICALRULES=t.world.rules, XComGameState_Ability=lambda x:x,
               XComGameState_Effect=lambda x:x, X2Effect_ApplyWeaponDamage=lambda x:x,
               X2Condition_UnitEffects=lambda x:x, X2Condition_UnitValue=lambda x:x, eCheck_Exact="exact",
               X2Ability_DefaultAbilitySet=NS(ImmobilizedValueName="fixed"), BoundStatusName="Bind",
               APX_UnitStats=NS(OnHitOnly=t.scene.facts.uc["OnHitOnly"]), APX_SquadPlanner=NS(IsLocalSoldier=squad),
               APX_BindMiss=NS(PostShieldDamage=damage), eStat_HP="hp", eStat_ShieldHP="shield",
               eStat_ArmorPiercing="pierce", string=str, Samples=UCArray(), NewRow=row)
    defaults = dict(RescueShot="Cache=NS();",PhysicalHit="Hit=none;", ReadInputs="Cache=NS();", Factor="Row=NewRow();",
                    ReadPreview="Low=NS(); High=NS(); AllowsShield=0;", Multiplier="global Detail;")
    for name, params in re.findall(r"\bfunction\s+\w+\s+(\w+)\s*\(([^)]*)\)\s*\{", SOURCE, re.S):
        body = function_body(SOURCE, name).replace('Suffix = "," $ Row.Support;','Suffix = "," + str(Row.Support);')
        body = body.replace("foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Member)",
                            "foreach XCOMHISTORY.members(Member)")
        body = body.replace("class'X2Condition_UnitValue'", "NativeClasses['X2Condition_UnitValue']")
        body = body.replace("class'X2Ability_DefaultAbilitySet'.default.", "X2Ability_DefaultAbilitySet.")
        body = re.sub(r"class'(APX_\w+)'\.static\.", r"\1.", body)
        body = body.replace("Hit.GetDamagePreview(", "AllowsShield = Hit.GetDamagePreview(")
        args = ",".join(part.split()[-1] for part in params.split(","))
        fn = compile_fragment(name, args, defaults.get(name, "")+body, env)
        env[name] = FunctionType(fn.__code__, env)
    instance = NS(**env)
    for name, fn in env.items():
        if isinstance(fn, FunctionType) and fn.__globals__ is env:
            setattr(instance, name, FunctionType(fn.__code__, vars(instance)))
    return instance


class BindTests(unittest.TestCase):
    """Combine the renamed chain and real map reader with one native input cache."""

    def setUp(self):
        """Use a three-input routine, an unavailable ability and a non-input trigger."""
        self.t = t = prior.PullGeometryTests()
        t.setUp()
        self.s = s = t.unit
        s.hp, s.shield, s.armor = 3, 0, 0
        s.GetCurrentStat = lambda name:getattr(s,name)
        s.GetArmorMitigationForUnitFlag = lambda:s.armor
        s.GetRupturedValue = lambda:0
        s.IsImmuneToDamage = lambda _:False
        s.AffectedByEffects = UCArray()
        t.enemy.AffectedByEffects = UCArray()
        t.enemy.GetCurrentStat = lambda _:0
        t.f.h.members = [s,t.f.source,t.f.other]
        for member in t.f.h.members[1:]:
            member.Abilities = UCArray()
        self.link = t.f.objects[102]
        self.link.SourceAmmo = ref(0)
        self.hit = hit = t.scene.hold.AbilityTargetEffects[2]
        self.part = NS(DamageType="Melee",Damage=2,Spread=0,PlusOne=25,Rupture=0,Shred=0,Pierce=-1)
        vars(hit).update(pull.on_hit(MinStatContestResult=0, MaxStatContestResult=0,
            DamageTypes=UCArray(["ViperCrush"]),DamageTag="",bExplosiveDamage=False,
            bBypassShields=False,bIgnoreArmor=False,EffectDamageValue=self.part,
            GetDamagePreview=Mock(side_effect=self.preview)))
        self.move = pull.effect("X2Condition_UnitValue", m_aCheckValues=UCArray([
            NS(UnitValue="fixed",ConfigValue=NS(CheckType="exact",Value=0))]))
        self.actions = UCArray()
        s.Abilities = UCArray()
        for i, conditions in enumerate(([self.move],[pull.exclusions("Bind")],[],[],[]), 105):
            template = pull.template("Local"+str(i), shooter_conditions=conditions)
            t.f.objects[i] = NS(ObjectID=i, OwnerStateObject=ref(12), bRemoved=False, GetMyTemplate=Mock(return_value=template))
            s.Abilities.append(ref(i))
            self.actions.append(NS(AbilityObjectRef=ref(i),bInputTriggered=i!=108,
                                   AvailableCode="AA_Success" if i!=109 else "AA_NoTargets"))
        t.world.rules.GetCachedUnitActionPlayerRef = lambda:ref(1)
        t.world.rules.GetGameRulesCache_Unit = Mock(side_effect=self.cache)
        t.scene.new_impact = lambda:bind_methods(t)
        t.scene.t.APX_AidExposure = t.scene.view()
        t.view = t.capture()
        self.v = t.view.Impact

    def cache(self, actor, output):
        """Expose current player offers for one and only one soldier."""
        self.assertEqual(self.s.ObjectID, actor.ObjectID)
        output.UnitObjectRef = actor
        output.LastUpdateHistoryIndex = self.t.index
        output.AvailableActions = self.actions
        return True

    def preview(self, target, link, primary, low, high, shield):
        """Supply the SDK preview endpoints without supplying the probabilities to the calculation."""
        self.assertEqual((12,self.link,True,0),(target.ObjectID,link,primary,shield))
        for part, bonus in ((low,0),(high,int(self.part.PlusOne>0))):
            part.Damage = self.part.Damage + bonus
            part.BonusDamageInfo = UCArray()
            part.Pierce, part.Shred, part.Rupture = self.part.Pierce, 0, 0
        return 0 if self.hit.bBypassShields else high.Damage

    def inspect(self):
        """Read a fresh sample through the installed state ID, before per-decision caching."""
        result = row(LinkID=102)
        result.Gate = self.v.Inspect(self.s, self.t.enemy, result)
        return result

    def test_installed_damage(self):
        """Check exact effect type, chance gate and uniqueness, independent of ability name."""
        v, template = self.v, self.t.scene.hold
        self.assertIs(self.hit, v.PhysicalHit(template))
        self.assertTrue(v.SupportsHit(self.hit))
        self.assertIsNone(v.PhysicalHit(None))
        with patch.object(self.hit,"ApplyChance",80):
            self.assertIsNone(v.PhysicalHit(template))
        template.AbilityTargetEffects.append(self.hit)
        self.assertIsNone(v.PhysicalHit(template))
        template.AbilityTargetEffects.pop()
        for key in ("Spread","Shred","Rupture","PlusOne"):
            with patch.object(self.part,key,101):
                self.assertFalse(v.SupportsHit(self.hit))
        with patch.object(self.link,"GetMyTemplate",lambda:None):
            self.assertEqual("source_unknown",self.inspect().Gate)
        with patch.object(self.link,"SourceWeapon",ref(33)):
            self.assertEqual("source_unknown",self.inspect().Gate)
        with patch.object(self.hit,"DamageTypes",UCArray(["Other"])):
            self.assertEqual("hit_unknown", self.inspect().Gate)
        self.hit.GetDamagePreview.assert_not_called()

    def test_action_restrictions_and_reserve(self):
        """Exclusions are a lower bound, including StandardMove's separate immobilization check."""
        v, t = self.v, self.t
        current = row()
        self.assertTrue(v.ReadInputs(self.s,current))
        self.assertEqual((3,2), (current.Inputs,current.Blocked))
        for conditions, expected in (([],0),([None],-1),([self.move],1),([pull.exclusions("Other")],0)):
            self.assertEqual(expected,v.InputGate(pull.template("local",shooter_conditions=conditions)))
        self.move.m_aCheckValues[0].ConfigValue.Value = 1
        self.assertEqual(0,v.InputGate(pull.template("move",shooter_conditions=[self.move])))
        t.f.source.NumActionPoints = lambda:0
        self.assertEqual(0,v.LastAble(self.s))
        with patch.object(t.f.source,"IsAbleToAct",lambda:False):
            self.assertEqual(1,v.LastAble(self.s))
        with patch.object(t.f.source,"IsUnitAffectedByEffectName",lambda _:True):
            self.assertEqual(0,v.LastAble(self.s))
        with patch.object(t.f.objects[105],"OwnerStateObject",ref(21)):
            self.assertEqual("actions_unknown",self.inspect().Gate)
        self.actions[-1].AbilityObjectRef = ref(105)
        self.assertFalse(v.ReadInputs(self.s,row()))

    def test_defenses_and_immunity(self):
        """At positive armor, -1 pierce increases mitigation before absorption, even at 1 HP."""
        v, s = self.v,self.s
        for value in (0,-1,1.5,float("nan"),10001):
            self.assertEqual(value==0,v.ValidStat(value))
        s.armor,s.shield,s.hp = 1,1,1
        current = row()
        self.assertTrue(v.ReadDefense(s,self.hit,current))
        self.assertTrue(v.ReadPreview(s,self.t.enemy,self.link,self.hit,current))
        self.assertEqual((-1,0,0), (current.Pierce,v.HealthDamage(3,current),v.ZeroChance(current)))
        self.hit.bBypassShields = True
        self.assertEqual(100,self.inspect().Zero)
        self.hit.bIgnoreArmor = True
        current = self.inspect()
        self.assertEqual((0,0,3), (current.Armor,current.Shield,v.HealthDamage(3,current)))
        self.hit.GetDamagePreview.reset_mock()
        for kind in ("Melee","ViperCrush"):
            s.IsImmuneToDamage = lambda name:name==kind
            current = self.inspect()
            self.assertEqual(("immune",0,0,2),(current.Gate,current.High,current.Zero,current.Blocked))
        self.hit.GetDamagePreview.assert_not_called()
        s.GetRupturedValue = lambda:1
        self.assertEqual("defense_unknown",self.inspect().Gate)

    def test_modifier_contract(self):
        """Accept a consistent modified preview, reject unresolved effects and distorted endpoints."""
        t, s = self.t,self.s
        s.AffectedByEffects.append(ref(201))
        self.assertFalse(self.v.CanPreview(s))
        active = NS(ObjectID=201,bRemoved=False,ApplyEffectParameters=NS(TargetStateObjectRef=ref(12)),
                    GetX2Effect=lambda:pull.effect("X2Effect_Sustain"))
        t.f.objects[201] = active
        self.assertEqual("defense_unknown",self.inspect().Gate)
        active.GetX2Effect = lambda:pull.effect("X2Effect_PersistentStatChange")
        self.assertTrue(self.v.CanPreview(s))
        t.enemy.GetCurrentStat = lambda _:2
        def modified(target, link, primary, low, high, shield):
            """Add one to each endpoint and optionally supply a conflicting high roll."""
            self.preview(target, link, primary, low, high, shield)
            for endpoint in (low,high):
                endpoint.BonusDamageInfo.append(NS(Value=1,bIsRupture=False))
            low.Damage += 1
            high.Damage += delta
            return high.Damage

        self.hit.GetDamagePreview.side_effect = modified
        delta = 1
        current = self.inspect()
        self.assertEqual((3,4,1,100),(current.Low,current.High,current.Pierce,current.Zero))
        self.assertFalse(self.v.MatchesBase(NS(Damage=4,BonusDamageInfo=UCArray()),2))
        delta = 2
        self.assertEqual("preview_unknown",self.inspect().Gate)
        self.hit.GetDamagePreview.side_effect = lambda *_:0
        # The UC default struct on missing preview contains only zeros.
        self.v.NS = lambda:NS(Damage=0)
        self.assertEqual("preview_unknown",self.inspect().Gate)

    def test_rescue_now(self):
        """Check target loss, current AP and stale cache independently of future opportunities."""
        t, v = self.t,self.v
        member = t.f.source
        member.Abilities = UCArray([ref(455)])
        member.NumActionPoints = lambda:1
        member.GetReference = lambda:ref(member.ObjectID)
        t.f.objects[455] = NS(ObjectID=455, bRemoved=False, OwnerStateObject=member.GetReference(),
                              GetMyTemplateName=lambda:"SniperStandardFire")
        targets = UCArray([NS(PrimaryTarget=ref(t.enemy.ObjectID),AdditionalTargets=UCArray())])
        action = NS(AbilityObjectRef=ref(455),bInputTriggered=True, AvailableCode="AA_Success",AvailableTargets=targets)
        def cache(actor, output):
            """Expose a legal shot only on the current partner."""
            output.UnitObjectRef,output.LastUpdateHistoryIndex = actor,t.index
            output.AvailableActions = UCArray([action])
            return True
        t.world.rules.GetGameRulesCache_Unit.side_effect = cache
        self.assertEqual(1,v.RescueStatus(self.s,t.enemy.ObjectID))
        targets.clear()
        self.assertEqual(-1,v.RescueShot(member,t.enemy.ObjectID))
        t.world.rules.GetGameRulesCache_Unit.side_effect = lambda *_:False
        self.assertEqual(0,v.RescueShot(member,t.enemy.ObjectID))
        member.NumActionPoints = lambda:0
        self.assertEqual(-1,v.RescueShot(member,t.enemy.ObjectID))
        sample = row(Gate="preview",Health=3,Low=2,High=3,Chance=25,Zero=25,Support=-1)
        self.assertEqual(1.34375,v.Multiplier(sample))
        evidence = prior.LOG.EVIDENCE.bind_impact(v.Detail,"bind_possible")
        self.assertEqual(-1,evidence["rescue_shot_now"])
        self.assertEqual(1.34375,prior.LOG.EVIDENCE.movement_floors(
            1,"bind_possible",{},evidence)[0])

    def test_pricing_and_cache(self):
        """One conditional floor per actor/link. Cache success and failure, never an old frame."""
        t, v = self.t,self.v
        self.assertEqual(1.25, v.Factor(self.s,t.enemy,102))
        self.assertEqual("preview,3,0,0,-1,2,3,25,25,0,3,2",v.Detail)
        self.assertTrue(t.view.BeginMovement(self.s,True))
        self.assertEqual(45,t.view.MovementRisk(self.s,self.s.TileLocation,0))
        self.assertEqual(80,t.view.MovementRisk(self.s,prior.tile(27),80))
        self.hit.GetDamagePreview.assert_called_once()
        t.world.rules.GetGameRulesCache_Unit.assert_called_once()
        self.assertEqual(1,v.Factor(self.s,t.enemy,999))
        self.assertEqual("source_unknown",v.Detail)
        self.assertEqual(2,len(v.Samples))
        self.assertEqual(1.5,v.Multiplier(row(Gate="immune",Last=1)))
        self.assertEqual("preview_unknown",v.Describe(row(Gate="preview_unknown")))
        t.view = t.capture()
        self.hit.GetDamagePreview.reset_mock()
        self.hit.GetDamagePreview.side_effect = lambda *_:0
        t.view.Impact.NS = lambda:NS(Damage=0)
        self.assertTrue(t.view.BeginMovement(self.s,True))
        for x in (25,26):
            self.assertEqual(36,t.view.MovementRisk(self.s,prior.tile(x),7))
        self.assertEqual("preview_unknown",t.view.Impact.Detail)
        self.hit.GetDamagePreview.assert_called_once()
        t.f.h.frames[-1] = object()
        self.assertEqual(7,t.view.MovementRisk(self.s,prior.tile(25),7))

    def test_rank_and_report(self):
        """At equal exposure a floor of 36 permits a step from 46. A floor of 45 or more vetoes it."""
        t = self.t
        self.s.TileLocation = prior.tile(33)
        end = prior.tile(31)
        path = UCArray([self.s.TileLocation,end])
        for hp,last,zero,floor,allow in ((2,0,100,72,False),(3,0,25,45,False),
                                        (5,0,0,36,True),(5,1,0,54,False),(3,1,25,58.5,False)):
            with self.subTest(hp=hp,last=last):
                self.s.hp = hp
                t.f.source.IsAbleToAct = lambda:not last
                t.view = t.capture()
                self.assertEqual(allow,t.rank(end,46,3))
                marker = t.marker(path,allow)
                decision,summary = t.report(marker,revision="v149")
                sample, = decision["pull_geometry"]
                self.assertEqual(floor,sample["end"]["adjusted"])
                impact = sample["end"]["bind_impact"]
                self.assertEqual([2,3],impact["hp_damage"])
                self.assertEqual([2,min(3,hp)],impact["hp_loss"])
                self.assertEqual((zero,last),(impact["zero_hp_pct"],impact["last_able"]))
                self.assertIn(f"zero_hp={zero}%",summary)
                self.assertIn("future_inputs=unknown",summary)
                self.assertEqual("not_applicable",sample["origin"]["bind_impact"]["status"])

    def test_control_to_order_and_report(self):
        """Protect the low-HP soldier, then send only a current player order with the matching endpoint."""
        t = self.t
        self.s.hp = 2
        end = prior.tile(26)
        t.world.walls.add(prior.key(end))
        self.assertTrue(t.rank(end,14,4))
        path = UCArray([self.s.TileLocation,end])
        marker = t.marker(path)
        choice = "kind=move|unit=12|move_planner=mission|x=26|y=20|z=1|accepted=True"
        decision, summary = t.report(marker,choice,"v149")
        sample, = decision["pull_geometry"]
        self.assertTrue(sample["matches_choice"])
        self.assertAlmostEqual(25.2,sample["end"]["floor"])
        self.assertIn("hp_loss=[2, 2]",summary)
        self.assertNotEqual("matched_result",decision["status"])
        for old,new in (("origin_impact=","omit="),("preview,2","immune,2"),("25,100","25,25"),
                        ("3,2","3,4"),("end_floor=25.2","end_floor=12.6"),("end_impact=preview","end_impact=bad"),
                        ("end_impact=preview,2","end_impact=preview,1"),("2,3,25","2,4,25")):
            with self.subTest(field=old):
                self.assertIn(old,marker)
                self.assertNotIn("pull_geometry",t.report(marker.replace(old,new),choice,"v149")[0])
        execute = t.dispatcher(path)
        with patch.object(self.s,"GetAssociatedPlayerID",lambda:2):
            execute()
        with patch.object(t.world.rules,"GetCachedUnitActionPlayerRef",lambda:ref(2)):
            execute()
        t.send.assert_not_called()
        execute()
        t.send.assert_called_once()
        self.assertIs(self.s,t.send.call_args.args[0])
        self.assertEqual(path,t.send.call_args.args[1])
        self.assertEqual(prior.tile(20),t.enemy.TileLocation)

    def test_incomplete_or_unneeded_preview(self):
        """Keep the original floor with a reason. Immunity preserves control. Out-of-range skips the hit."""
        t = self.t
        end = prior.tile(33)
        path = UCArray([self.s.TileLocation,end])
        self.assertEqual(0,len(self.v.Samples))
        with patch.object(t.world.rules,"GetGameRulesCache_Unit",lambda *_:False):
            self.assertTrue(t.rank(end,0,0))
            decision,summary = t.report(t.marker(path),revision="v149")
            self.assertEqual(36,decision["pull_geometry"][0]["origin"]["floor"])
            self.assertIn("impact=actions_unknown",summary)
        t.view = t.capture()
        self.s.IsImmuneToDamage = lambda _:True
        self.assertTrue(t.rank(end,0,0))
        decision,_ = t.report(t.marker(path),revision="v149")
        impact = decision["pull_geometry"][0]["origin"]["bind_impact"]
        self.assertEqual(("immune",0,[0,0]),(impact["status"],impact["zero_hp_pct"],impact["hp_loss"]))
        t.world.high.update(t.world.free)
        t.view = t.capture()
        self.assertTrue(t.rank(end,0,0))
        self.assertEqual(0,len(t.view.Impact.Samples))
        self.hit.GetDamagePreview.assert_not_called()

    def test_epoch_during_preview(self):
        """Discard the entire sample when the world changes during a native call."""
        def replace_frame(*args):
            """Model a same-index reload after native endpoints have been filled."""
            self.t.f.h.frames[-1] = object()
            return self.preview(*args)

        view = self.t.view
        self.hit.GetDamagePreview.side_effect = replace_frame
        self.assertTrue(view.BeginMovement(self.s,True))
        self.assertEqual(4,view.MovementRisk(self.s,self.s.TileLocation,4))
        self.assertFalse(view.Positions)
        self.assertFalse(view.CurrentDecision())

    def test_rolls_and_reader(self):
        """Check the change in probabilities for identical min and max damage, including extremes."""
        reader = prior.LOG.EVIDENCE
        self.assertEqual(0,reader.bind_damage(3,1,-1,1))
        self.assertEqual(3,reader.bind_damage(3,0,-1,0))
        self.assertEqual("", reader.impact_summary({}))
        for chance in (0,25,75,100):
            self.part.PlusOne = chance
            current = self.inspect()
            self.assertEqual((chance,2+int(chance>0)), (self.v.ZeroChance(current),current.High))
            token = self.v.Describe(current)
            parsed = reader.bind_impact(token,"bind_possible")
            self.assertEqual(chance,parsed["zero_hp_pct"])
            self.assertIn(f"zero_hp={chance}%",reader.impact_summary(dict(bind_impact=parsed)))
            self.assertIsNone(reader.bind_impact(token,"pull_only"))
            self.assertIsNone(reader.bind_impact(token+",0","bind_possible"))


@unittest.skipUnless(os.environ.get("APX_SDK_SOURCE_ROOT"), "requires private WOTC source")
class ImpactSDKTests(unittest.TestCase):
    """Check assumptions that can be resolved from the installed SDK without executing the game."""

    def test_impact_and_input_declarations(self):
        """Tie direct damage, actor restrictions and later escalation to different SDK methods."""
        read = prior.aid.AidSDKTests.read
        bind = function_body(read("X2Ability_Viper"),"CreateBindAbility")
        for token in ("X2AbilityToHitCalc_DeadEye","Viper_Bind_BaseDamage","'ViperCrush'","'Melee'",
                      "AddTargetEffect(PhysicalDamageEffect)","AddShooterEffect(ActionPointsEffect)"):
            self.assertIn(token, bind)
        self.assertIn("eHit_Success",function_body(read("X2AbilityToHitCalc_DeadEye"),"RollForAbilityHit"))
        later = function_body(read("X2Effect_ViperBindSustained"),"GetDefendingDamageModifier")
        self.assertIn("'BindSustained'",later)
        self.assertIn("FullTurnsTicked > 1",later)
        bound = function_body(read("X2StatusEffects"),"BoundEffectAdded")
        self.assertIn("ImmobilizedValueName, 1",bound)
        self.assertNotIn("ActionPoints",bound)
        self.assertIn("ImmobilizedValueName, 0",function_body(read("X2Ability_DefaultAbilitySet"),"AddStandardMoveAbility"))
        self.assertIn("AA_UnitIsBound",function_body(read("X2AbilityTemplate"),"GetShooterEffectExclusions"))
        for token in ("SYNC_RAND","CalculateDamageAmount(","ActivateAbility(","GameStateMoveUnitSingle(","ModifyStateObject("):
            self.assertNotIn(token,SOURCE)

    @unittest.skipUnless(os.environ.get("APX_GAME_CONFIG_ROOT") and os.environ.get("APX_SDK_CONFIG_ROOT"),
                         "requires game and SDK configs")
    def test_damage_contract(self):
        """Verify both installed values and the signed armor branch behind the public fixtures."""
        for variable in ("APX_GAME_CONFIG_ROOT","APX_SDK_CONFIG_ROOT"):
            config = (Path(os.environ[variable])/"DefaultGameData_WeaponData.ini").read_text(encoding="latin1")
            declaration, = re.findall(r"^Viper_Bind_BaseDamage\s*=\s*\(([^)]+)\)",config,re.I|re.M)
            numbers = dict(re.findall(r"(\w+)\s*=\s*(-?\d+)",declaration))
            self.assertEqual(["2","0","25","-1","0"],[numbers[k] for k in ("Damage","Spread","PlusOne","Pierce","Shred")])
        sdk = prior.aid.AidSDKTests.read("X2Effect_ApplyWeaponDamage")
        damage = function_body(sdk,"CalculateDamageAmount")
        self.assertLess(damage.index("ArmorMitigation != 0"),damage.index("ArmorMitigation -= ArmorPiercing"))
        self.assertIn("ArmorMitigation = WeaponDamage - 1",damage)
        self.assertIn("PlusOneDamage(BonusEffectDamageValue.PlusOne)",damage)
        self.assertIn("SYNC_RAND(100) < Chance",function_body(sdk,"PlusOneDamage"))
