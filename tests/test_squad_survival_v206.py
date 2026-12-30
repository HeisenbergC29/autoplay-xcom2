"""#657. Evaluate the live planning methods with disposable SDK-shaped inputs."""
import re
from math import sqrt
from types import FunctionType, SimpleNamespace as NS
import unittest
from unittest.mock import Mock

from test_live_unit_stats import UCArray
from test_routine_contact_budget_v55 import compile_fragment
from test_ui_gating import CLASSES, CHECKS, function_body


def method(owner, name, params, env, prefix="", changes=()):
    """Translate class references, foreach iterators and caller-supplied native out bindings."""
    body = function_body(CHECKS.without_comments((CLASSES / ("APX_"+owner+".uc")).read_text()), name)
    body = re.sub(r"class'(\w+)'\.(?:static|default|const)\.", r"\1.", body)
    body = re.sub(r"`XCOMHISTORY.IterateByClassType\(class'XComGameState_Unit', (\w+)\)", r"Units(\1)", body)
    for old, new in changes:
        body = body.replace(old, new)
    code = compile_fragment(name, params, prefix + body, env).__code__
    env[name] = FunctionType(code, env)
    return env[name]


def actor(key, pos):
    """Build a player unit without assuming AP implies a shot."""
    return NS(ObjectID=key, TileLocation=pos, bRemoved=False, bRemovedFromPlay=False,
              IsMindControlled=lambda:False, IsAbleToAct=lambda:True, IsImmuneToDamage=lambda _:False,
              IsRobotic=lambda:False, IsUnitAffectedByEffectName=lambda _:False, NumActionPoints=lambda:1,
              GetAssociatedPlayerID=lambda:7, GetReference=lambda:NS(ObjectID=key))


class SurvivalTests(unittest.TestCase):
    """Use one tiny two-survivor frame across the lethal-contact and rescue decisions."""

    def setUp(self):
        """Install living allies, one visible caster, a clear sight line and an owned shot."""
        self.a, self.b, self.foe = actor(1, 0), actor(2, 8), actor(9, 10)
        self.foe.FindAbility = lambda _:NS(ObjectID=55)
        self.foe.GetCurrentStat = lambda _:6
        self.a.IsEnemyUnit = lambda unit:unit == self.foe
        self.spin = NS(bRemoved=False, OwnerStateObject=NS(ObjectID=9),
                       GetMyTemplateName=lambda:"Mindspin", GetCooldownRemaining=lambda:1)
        self.objects = {55:self.spin, 9:self.foe}
        self.squad = NS(IsLocalSoldier=lambda u,p:u.GetAssociatedPlayerID()==p,
                        HasCurrentOpeningShot=Mock(return_value=True), HasAmbushShotAmmo=lambda *_:True)
        self.env = dict(Units=[self.a, self.b], APX_SquadPlanner=self.squad, INDEX_NONE=-1,
                        XComGameState_Unit=lambda u:u, XComGameState_Ability=lambda a:a,
                        XCOMHISTORY=NS(GetGameStateForObjectID=self.objects.get, GetCurrentHistoryIndex=lambda:17),
                        XWORLD=NS(GetPositionFromTileCoordinates=lambda x:x, CanSeeTileToTile=lambda *_:True),
                        XComWorldData=NS(WORLD_METERS_TO_UNITS_MULTIPLIER=1), eStat_SightRadius=0,
                        X2Ability_CarryUnit=NS(CarryUnitEffectName="Carry"), VSize=abs, Visibility=NS(),
                        FMin=min, FMax=max, Max=max, UCArray=UCArray)

    def test_present_shot_or_kill(self):
        """A last non-finisher cannot inherit the focus award after a miss or control change."""
        qualify = method("RevealedFocus", "Qualifies", "Soldier,Enemy,KillChance", self.env)
        self.assertTrue(qualify(self.a, self.foe, 0))
        self.squad.HasCurrentOpeningShot.assert_called_once_with(self.b, self.foe)
        self.squad.HasCurrentOpeningShot.return_value = False
        self.assertFalse(qualify(self.a, self.foe, 0))
        self.squad.HasCurrentOpeningShot.return_value = True
        self.b.IsMindControlled = lambda:True
        self.assertFalse(qualify(self.a, self.foe, 0))
        self.assertTrue(qualify(self.a, self.foe, .13))

    def test_partner_control_directions(self):
        """Capture through cost for either exposed partner. Never add duplicate caster premiums."""
        env = self.env
        env.update(NewPair=lambda:NS(Soldiers=UCArray(), Casters=UCArray()))
        method("PairedControl","HasSpin","Enemy",env)
        capture = method("PairedControl","Capture","Observer,Known",env,
                         changes=[("new class'APX_PairedControl'", "NewPair()")])
        refs = [NS(ObjectID=9)] * 2
        view = capture(self.a, refs)
        self.assertEqual(1, len(view.Casters))
        env.update(vars(view))
        for name, params in (("SpinSource","Soldier,Tile,ExcludeID"), ("Begin","Mover"),
                             ("RememberBind","EnemyID"), ("Cost","Soldier,Tile,BindSource")):
            method("PairedControl", name, params, env, "global HelperSpin,HelperBind;")
        self.assertEqual(self.b, env["Begin"](self.a))
        self.assertEqual([0,18,0], [env["Cost"](self.a,0,k) for k in (0,8,9)])
        self.b.IsImmuneToDamage = lambda _:True
        env["Begin"](self.a)
        self.assertEqual(0, env["Cost"](self.a,0,8))
        env["RememberBind"](8)
        self.assertEqual([0,18], [env["Cost"](self.a,t,0) for t in (3,4)])
        env["XWORLD"].CanSeeTileToTile = lambda *_:False
        self.assertEqual(0, env["Cost"](self.a,4,0))
        self.spin.GetCooldownRemaining = lambda:2
        self.assertIsNone(capture(self.a,refs))
        self.spin.GetCooldownRemaining = lambda:0
        env["Units"].append(actor(3,5))
        self.assertIsNone(capture(self.a,refs))

    def test_exit_shortlist(self):
        """Check the current native origin, farthest untried blue endpoints and a rebuilt path."""
        def tile(x, y, z=0):
            """Construct a value-like coordinate for the native cache."""
            return NS(X=x,Y=y,Z=z)
        origin, first, left, right = tile(0,0),tile(-6,0),tile(-4,5),tile(-5,-4)
        self.a.TileLocation, self.foe.TileLocation = origin,tile(1,0)
        cache = NS(UpdateTileCacheIfNeeded=Mock(), GetCacheOriginAndMaxCost=lambda:(origin,20),
                   GetAllPathableTiles=lambda arr,_:arr.extend([origin,first,left,right,tile(-18,1)]),
                   GetPathCostToTile=lambda p:abs(p.X)+abs(p.Y),
                   BuildPathToTile=lambda p,arr:arr.extend([origin,p]) is None)
        self.a.GetVisualizer = lambda:NS(m_kReachableTilesCache=cache,GetMobility=lambda:10)
        env = self.env
        env.update(Cache=None,Tried=UCArray(),Tiles=UCArray(),Square=lambda x:x*x,Sqrt=sqrt,XGUnit=lambda x:x)
        begin = method("ConeEscape","Begin","Soldier,TargetID,HistoryIndex,First",env,
                       "global Cache,Origin,Blue,Source;",
                       [("Cache.GetCacheOriginAndMaxCost(Origin, Maximum);","Origin,Maximum=Cache.GetCacheOriginAndMaxCost();")])
        rank = method("ConeEscape","Rank","Candidate",env)
        probe = method("ConeEscape","BuildNext","Path",env,changes=[
            ("(Tiles.Length + 191) / 192","(Tiles.Length + 191) // 192"),
            ("for (Index = 0; Index < Tiles.Length; Index += Stride)", "for Index in range(0,Tiles.Length,Stride)")])
        path = UCArray([origin,first])
        self.assertFalse(begin(self.a,9,16,path))
        self.assertTrue(begin(self.a,9,17,path))
        self.assertEqual(-1,rank(tile(0,0,2)))
        self.assertEqual(-1,rank(first))
        for expected in (left,right):
            self.assertTrue(probe(path))
            self.assertEqual([origin,expected],path)
        self.assertFalse(probe(path))
        self.assertEqual([],path)

    def test_landing_and_grenade_costs(self):
        """Account for added separation and grenade exposure without rewarding an unknown exit."""
        self.env.update(NearestSupportDistance=lambda _,t:t, IsCurrent=lambda:True)
        landing = method("MissionPlanner","LandingSupportCost","Soldier,Tile",self.env)
        self.assertEqual([0,0,15,18],[landing(self.a,t) for t in (0,8,13,16)])
        self.a.TileLocation = 14
        self.assertEqual(0, landing(self.a,13))
        cost = method("ControlledGrenadeThreat","MovePenalty","Soldier,Path",self.env)
        for before, after, value in ((-1,3,0),(3,-1,0),(3,2,0),(3,3,6),(0,3,18)):
            self.env["EstimateRisk"] = lambda _,t:before if t==14 else after
            self.assertEqual(value,cost(self.a,UCArray([14,15])))

    def test_cover_followup(self):
        """Several weapons still count once. AP, cache, owner and ammunition gate opening value."""
        env = self.env
        target = NS(PrimaryTarget=NS(ObjectID=9))
        shot = NS(OwnerStateObject=NS(ObjectID=2), bRemoved=False,
                  GetMyTemplateName=lambda:"StandardShot", GetShotBreakdown=lambda *_:60,
                  GetMyTemplate=lambda:NS(CanAfford=lambda *_:"AA_Success"))
        self.objects[34] = shot
        candidate = NS(AbilityObjectRef=NS(ObjectID=34), AvailableCode="AA_Success", bInputTriggered=True,
                       bFreeAim=False, AvailableTargets=[target])
        cache = NS(AvailableActions=[candidate]*2, UnitObjectRef=NS(ObjectID=2), LastUpdateHistoryIndex=17)
        env.update(TACTICALRULES=NS(GetGameRulesCache_Unit=lambda *_:True), UnitCache=cache, CT_None=0,
                   CT_Standing=2, Angle=0, Breakdown=NS())
        env["XWORLD"].GetCoverTypeForTarget=lambda *_:2
        for name, args in (("FreshHelper","SourceUnit,Ally,Cache"), ("FollowupShot","Ally,Candidate"),
                           ("CoverAimValue","Aim,bHigh"), ("CoverOpeningValue","SourceUnit,Enemy")):
            method("AreaAttackPlanner",name,args,env,"Result=0;")
        cover = env["CoverOpeningValue"]
        self.assertEqual(8,cover(self.a,self.foe))
        self.assertEqual([0,4,1,0], [env["CoverAimValue"](x,False) for x in (0,45,95,100)])
        for obj, field, value in ((cache,"LastUpdateHistoryIndex",16),(shot.OwnerStateObject,"ObjectID",8),
                                  (self.b,"NumActionPoints",lambda:0),(self.squad,"HasAmbushShotAmmo",lambda *_:False)):
            saved = getattr(obj,field)
            setattr(obj,field,value)
            self.assertEqual(0,cover(self.a,self.foe))
            setattr(obj,field,saved)

    def test_aid_nominal_rifle(self):
        """Use a single ranged envelope, including shields, immunity and an unloaded gun."""
        gun = NS(Aim=5,BaseDamage=NS(Crit=2,DamageType="Projectile"))
        self.foe.GetCurrentStat = lambda _:95
        self.a.GetMyTemplate = lambda:NS(bCanTakeCover=True)
        self.env["XWORLD"].GetCoverTypeForTarget = lambda a,b,c:b
        self.env.update(eStat_Offense=2,eStat_Defense=2,CT_Standing=2,CT_MidLevel=1,
                        FClamp=lambda x,l,h:min(h,max(l,x)),
                        X2AbilityToHitCalc_StandardAim=NS(HIGH_COVER_BONUS=40,LOW_COVER_BONUS=20))
        method("MissionPlanner","AidPreventedHit","Soldier,Enemy,Weapon,Tile,Defense",self.env,"Angle=0;")
        item = NS(GetMyTemplate=lambda:gun, Ammo=1)
        self.foe.GetPrimaryWeapon = lambda:item
        self.foe.IsMeleeOnly = lambda:False
        self.env.update(X2WeaponTemplate=lambda x:x, CivilianThreatHit=lambda *_:4, eStat_HP=0,eStat_ShieldHP=1)
        value = method("MissionPlanner","AidGunValue","Soldier,Enemy,Tile,Defense",self.env)
        for hp, shield, defense, expected in ((4,0,20,10),(5,0,20,6),(5,0,10,3),(5,2,20,0)):
            self.a.GetCurrentStat = lambda s:(hp,shield,0)[s]
            self.assertEqual(expected,value(self.a,self.foe,0,defense))
        self.a.GetCurrentStat = lambda s:(4,0,0)[s]
        self.assertEqual([10,9,8],[value(self.a,self.foe,t,20) for t in (0,1,2)])
        for aim in (125,30):
            self.foe.GetCurrentStat = lambda _:aim
            self.assertEqual(0,value(self.a,self.foe,0 if aim>100 else 2,20))
        item.Ammo = 0
        self.assertEqual(0,value(self.a,self.foe,0,20))
        item.Ammo = 1
        self.a.IsImmuneToDamage = lambda _:True
        self.assertEqual(0,value(self.a,self.foe,0,20))

    def test_detour_must_reach_native_checks(self):
        """Only deferred non-empty shortlists advance to the path validation pass."""
        row = NS(Trace=NS(Steps=UCArray([9])))
        pending = method("MissionPlanner","HasSweepSteps","",dict(Trial=row))
        for stage, expected in (("detour",True),("held",True),("failed",False),("verified",False)):
            row.Trace.StepOutcome=stage
            self.assertEqual(expected,pending())
        row.Trace.Steps.clear()
        row.Trace.StepOutcome="detour"
        self.assertFalse(pending())
