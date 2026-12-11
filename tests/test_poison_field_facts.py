"""#145: execute nominal poison field metadata reader on an authorized snapshot."""
import os
from pathlib import Path
from types import SimpleNamespace as NS
import unittest

import test_unit_abilities as abilities
from test_live_unit_stats import UCArray, SOURCE
from test_ui_gating import CHECKS, function_body
from test_unit_equipment import weapon, SLOT


def cast_as(class_name):
    """Model native casts using class ancestry, not ability names."""
    return lambda obj: obj if obj is not None and obj.IsA(class_name) else None


def effect(name, *parents, **fields):
    """Build a loaded effect/style object with explicit declared metadata."""
    obj = abilities.Effect(name, *parents)
    vars(obj).update(fields)
    return obj


def poison_status(turns=5, **overrides):
    """Direct stock status template, separate from the world effect."""
    fields = dict(EffectName="Poisoned", DamageTypes=UCArray(["Poison"]),
                  iNumTurns=turns, bInfiniteDuration=False,
                  bConvertTurnsToActions=True)
    fields.update(overrides)
    return effect("X2Effect_PersistentStatChange", "X2Effect_Persistent", **fields)


def poison_world():
    """Exact stock world-effect class; instance duration intentionally differs."""
    return effect("X2Effect_ApplyPoisonToWorld", "X2Effect_World", Duration=99)


def cylinder(radius=0, height=3, weapon_radius=True, ground=True):
    """Cylinder fields are meters; weapon radius and explicit radius are additive."""
    return effect("X2AbilityMultiTarget_Cylinder", "X2AbilityMultiTarget_Radius",
                  fTargetRadius=radius, fTargetHeight=height,
                  bUseWeaponRadius=weapon_radius, bUseOnlyGroundTiles=ground)


def cursor(weapon_range=True, fixed=-1, squadsight=False, increase=0):
    """Loaded cursor restrictions, without invoking native targeting."""
    return effect("X2AbilityTarget_Cursor", bRestrictToWeaponRange=weapon_range,
                  FixedAbilityRange=fixed, bRestrictToSquadsightRange=squadsight,
                  IncreaseWeaponRange=increase)


def loaded(name="PoisonSpit", target=(), multi=None, style=None, target_style=None, shooter=()):
    """Build a nominal ability from mechanism objects; never simulate activation."""
    result = abilities.template(name, target=target,
        multi=[poison_status(), poison_world()] if multi is None else multi,
        shooter=shooter, style=cylinder() if style is None else style)
    result.AbilityTargetStyle = cursor() if target_style is None else target_style
    return result


class PoisonFieldTests(unittest.TestCase):
    """Exercise all production helpers and the authorized installed index."""

    def setUp(self):
        """Use #122's native history fixture, then bind only new metadata fields."""
        self.fixture = abilities.InstalledAbilityTests()
        self.fixture.setUp()
        self.uc = self.fixture.uc
        native_names = ("X2Effect_ApplyPoisonToWorld", "X2Effect_PersistentStatChange",
                        "X2AbilityTarget_Cursor", "X2AbilityMultiTarget_Cylinder")
        self.uc.update(NativeClasses={name: NS(Name=name) for name in native_names},
            WorldStepUnits=96.0, WorldUnitsToMeters=1/64, WorldMeleeMeters=2.375,
            PoisonFieldDuration=2, PoisonStatusName="Poisoned",
            X2Effect_Persistent=cast_as("X2Effect_Persistent"),
            X2AbilityTarget_Cursor=cast_as("X2AbilityTarget_Cursor"),
            X2AbilityMultiTarget_Cylinder=cast_as("X2AbilityMultiTarget_Cylinder"),
            X2WeaponTemplate=lambda item: item if getattr(item, "kind", None) == "weapon" else None)
        self.weapon = weapon()
        self.weapon.iRange, self.weapon.iRadius = 12, 4
        self.item = self.fixture.equip(self.fixture.enemy, 201)
        self.item.GetMyTemplate.return_value = self.weapon

    def install(self, aid, tpl, source=201):
        """Install an actual ability reference on the authorized hostile."""
        return self.fixture.install(self.fixture.enemy, aid, tpl, source)

    def read(self, index=None, subject=21, arrays=None):
        """Invoke the real public reader and enforce scalar-row alignment."""
        arrays = [UCArray() for _ in range(4)] if arrays is None else arrays
        history = self.fixture.history
        ok = self.uc["ReadUnitPoisonFields"](history,
            history.index if index is None else index, 11, subject, *arrays)
        ids, sources, values, statuses = arrays
        self.assertEqual(len(ids),len(sources))
        self.sources=list(sources)
        width = self.uc["PoisonFactCount"]
        self.assertEqual(len(values), len(ids)*width)
        self.assertEqual(len(statuses), len(values))
        return ok, [(aid, list(values[i*width:(i+1)*width]),
                     list(statuses[i*width:(i+1)*width])) for i, aid in enumerate(ids)]

    def test_stock_and_renamed_mechanisms(self):
        """Same declared class and source facts yield identical nominal values."""
        self.install(101, loaded())
        self.install(102, loaded("RenamedAbility"))
        self.fixture.enemy.GetMyTemplate.return_value.Name = "RenamedUnit"
        self.weapon.DataName = "RenamedWeapon"
        ok, rows = self.read()
        self.assertTrue(ok)
        expected = [1,1,18,4,3,2,5,1,0,1,12,4,1]
        self.assertEqual([(101, expected, [1]*13), (102, expected, [1]*13)], rows)
        self.assertEqual([201,201],self.sources)
        # Re-read a changed loaded weapon/template in a later history.
        self.weapon.iRange, self.weapon.iRadius = 8, 6
        self.fixture.history.index += 1
        self.assertEqual([1,1,12,6,3,2,5,1,0,1,8,6,1], self.read()[1][0][1])

    def test_same_name_changed_radius_or_effect(self):
        """Same name does not override changed radius or missing world effect."""
        self.install(101, loaded(style=cylinder(radius=1.5, height=2, ground=False)))
        self.install(102, loaded(multi=[poison_status(7)]))
        self.install(103, loaded(multi=[effect("X2Effect_ApplySmokeToWorld","X2Effect_World")]))
        self.install(104, loaded(multi=[effect("X2Effect_ApplyWeaponDamage")]))
        self.install(105, loaded(multi=[],shooter=[poison_world()]))
        ok, rows = self.read()
        self.assertTrue(ok)
        self.assertEqual([1,1,18,5.5,2,2,5,0,1.5,1,12,4,1], rows[0][1])
        for _, values, statuses in rows[1:]:
            self.assertEqual((0,2,0,0), (values[0],statuses[0],values[5],statuses[5]))
        self.assertEqual((7,1),(rows[1][1][6],rows[1][2][6]))
        self.assertEqual(2, rows[2][2][6])

    def test_source_missing_only_dependent_fields_unknown(self):
        """Range/radius failure does not erase field duration, height or status."""
        self.install(101, loaded(), 999)
        self.install(102, loaded(style=cylinder(radius=2.5,weapon_radius=False),
                                 target_style=cursor(False,9)),0)
        self.install(103, loaded())
        self.item.GetMyTemplate.return_value = NS(kind="not-weapon")
        ok, rows = self.read()
        self.assertTrue(ok)
        self.assertEqual([1,1,0,0,3,2,5,1,0,1,0,0,0], rows[0][1])
        self.assertEqual([1,1,0,0,1,1,1,1,1,1,0,0,0], rows[0][2])
        self.assertEqual([1,1,9,2.5,3,2,5,1,2.5,0,0,0,0], rows[1][1])
        self.assertEqual([1]*10+[0,0,2], rows[1][2])
        self.assertEqual([0,0,201],self.sources)
        self.assertEqual(rows[0][1][:12],rows[2][1][:12])
        self.assertEqual(rows[0][2][:12],rows[2][2][:12])
        self.assertEqual((1,1),(rows[2][1][12],rows[2][2][12]))
        self.item.GetMyTemplate.return_value = self.weapon
        self.item.OwnerStateObject.ObjectID = 99
        self.assertEqual(0,self.read()[1][2][2][2])
        self.item.OwnerStateObject.ObjectID = 21
        self.item.InventorySlot = SLOT["Mission"]
        self.assertEqual(0,self.read()[1][2][2][3])

    def test_effect_scan_limits_and_evidence_merge(self):
        """Bound each list; positive exact evidence can survive another unknown list."""
        scan=self.uc["PoisonWorldEffectStatus"]
        merge=self.uc["CombinePoisonEvidence"]
        self.assertEqual(2,scan(UCArray()))
        self.assertEqual(0,scan(UCArray([None])))
        self.assertEqual(1,scan(UCArray([None,poison_world()])))
        self.assertEqual(0,scan(UCArray([poison_world()]*33)))
        self.assertEqual(0,scan(UCArray([effect("CustomPoison","X2Effect_ApplyPoisonToWorld")])))
        self.assertEqual(2,scan(UCArray([effect("X2Effect_World")])))
        for a,b,expected in ((0,1,1),(1,0,1),(2,2,2),(0,2,0),(2,0,0),(0,0,0)):
            self.assertEqual(expected,merge(a,b))
        self.install(101,loaded(target=[None]*33))
        self.install(102,loaded(multi=[poison_world()]*33))
        self.install(103,loaded(target=[poison_world()],multi=[None]))
        ok,rows=self.read()
        self.assertTrue(ok)
        self.assertEqual((1,2,0),(rows[0][2][0],rows[0][1][5],rows[0][2][6]))
        self.assertEqual((0,0,1),(rows[1][2][0],rows[1][2][5],rows[1][2][4]))
        self.assertEqual((1,1,0),(rows[2][2][0],rows[2][2][5],rows[2][2][6]))

    def test_duration_independent_and_conflicting(self):
        """Direct status nominal duration is never substituted for field lifetime."""
        scan=self.uc["DirectPoisonDuration"]
        merge=self.uc["CombinePoisonDuration"]
        self.assertEqual(-2,scan(UCArray([poison_world()])))
        self.assertEqual(5,scan(UCArray([poison_status(),poison_status()])))
        self.assertEqual(0,scan(UCArray([poison_status(0)])))
        for values in ([None], [poison_status()]*33, [poison_status(),poison_status(6)],
                       [poison_status(bInfiniteDuration=True)],
                       [poison_status(DamageTypes=UCArray())]):
            self.assertEqual(-1,scan(UCArray(values)))
        for a,b,expected in ((-2,5,5),(5,-2,5),(5,5,5),(5,6,-1),(-1,5,-1),(-2,-2,-2)):
            self.assertEqual(expected,merge(a,b))
        self.install(101,loaded(target=[poison_status(8)]))
        self.install(102,loaded(multi=[poison_world()]))
        self.uc["PoisonFieldDuration"] = 0
        ok,rows=self.read()
        self.assertTrue(ok)
        self.assertEqual((0,1,0),(rows[0][1][5],rows[0][2][5],rows[0][2][6]))
        self.assertEqual(2,rows[1][2][6])
        self.uc["PoisonFieldDuration"] = -1
        self.assertEqual(0,self.read()[1][0][2][5])

    def test_fixed_cursor_range_independent_of_weapon_modifier(self):
        """Read the actual fixed-range branch without a source; weapon modifiers stay unknown."""
        self.install(101, loaded(style=cylinder(radius=2.5,weapon_radius=False),
                                 target_style=cursor(False,9,increase=0)),0)
        self.install(102, loaded(style=cylinder(radius=2.5,weapon_radius=False),
                                 target_style=cursor(False,9,increase=2)),0)
        self.install(103, loaded(target_style=cursor(increase=2)))
        self.install(104, loaded(target_style=cursor()))
        self.install(105, loaded(style=cylinder(radius=2.5,weapon_radius=False),
                                 target_style=cursor(False,9,squadsight=True,increase=2)),0)
        ok, rows = self.read()
        self.assertTrue(ok)
        self.assertEqual([0,0,201,201,0],self.sources)
        # Compare all values and statuses, not merely the range.
        self.assertEqual(rows[0][1:],rows[1][1:])
        self.assertEqual([1,1,9,2.5,3,2,5,1,2.5,0,0,0,0],rows[1][1])
        self.assertEqual([1]*10+[0,0,2],rows[1][2])
        for modified, reference, expected_range in ((rows[2],rows[3],18),
                                                      (rows[4],rows[0],9)):
            self.assertEqual((0,0),(modified[1][2],modified[2][2]))
            self.assertEqual((expected_range,1),(reference[1][2],reference[2][2]))
            self.assertEqual(modified[1][:2]+modified[1][3:],
                             reference[1][:2]+reference[1][3:])
            self.assertEqual(modified[2][:2]+modified[2][3:],
                             reference[2][:2]+reference[2][3:])

    def test_cylinder_style_identifiers_do_not_shadow_stock_struct(self):
        """Keep exact native class and avoid the stock Object.Cylinder name."""
        source=CHECKS.without_comments(SOURCE.read_text(encoding="utf-8-sig"))
        self.assertIn("NominalPoisonRadius(X2AbilityMultiTarget_Cylinder CylinderStyle,",source)
        populate=function_body(source,"PopulatePoisonField")
        self.assertIn("local X2AbilityMultiTarget_Cylinder CylinderStyle;",populate)
        self.assertNotRegex(populate,r"\bCylinder\b")
        radius=function_body(source,"NominalPoisonRadius")
        self.assertNotRegex(radius,r"\bCylinder\b")
        self.assertIn("CylinderStyle.Class != class'X2AbilityMultiTarget_Cylinder'",radius)
        self.assertIn("CylinderStyle.Class != class'X2AbilityMultiTarget_Cylinder'",populate)

    def test_nominal_range_radius_boundaries(self):
        """Check tile-meter conversion, melee, sight, offsets and unsupported shape."""
        throw=self.uc["NominalCursorThrow"]
        radius=self.uc["NominalPoisonRadius"]
        self.assertEqual(18,throw(cursor(),self.weapon))
        self.assertEqual(8,throw(cursor(False,8),None))
        self.assertEqual(8,throw(cursor(False,8,increase=2),None))
        self.assertEqual(-1,throw(cursor(False,8,squadsight=True,increase=2),None))
        self.assertEqual(-1,throw(cursor(),None))
        self.assertEqual(-1,throw(cursor(squadsight=True),self.weapon))
        self.assertEqual(-1,throw(cursor(increase=2),self.weapon))
        self.assertEqual(-1,throw(None,self.weapon))
        self.weapon.iRange=0
        self.assertEqual(2.375,throw(cursor(),self.weapon))
        self.weapon.iRange=-1
        self.assertEqual(-1,throw(cursor(),self.weapon))
        self.assertEqual(4.5,radius(cylinder(.5),self.weapon))
        self.assertEqual(3,radius(cylinder(-1),self.weapon))
        self.assertEqual(2,radius(cylinder(2,weapon_radius=False),None))
        self.assertEqual(-1,radius(cylinder(),None))
        self.assertEqual(-1,radius(None,self.weapon))
        self.weapon.iRadius=-1
        self.assertEqual(-1,radius(cylinder(),self.weapon))

    def test_unrecognized_shape_and_exact_type(self):
        """Unknown subclass is not a proven stock cylinder or poison effect."""
        derived=effect("CustomCylinder","X2AbilityMultiTarget_Cylinder")
        self.install(101,loaded(style=derived))
        self.install(102,loaded(style=effect("X2AbilityMultiTarget_Radius")))
        self.install(103,loaded(multi=[effect("CustomPoison","X2Effect_ApplyPoisonToWorld")]))
        # Same class name in another package is not the native class object.
        fake=poison_world()
        fake.Class.Package="Other"
        self.install(104,loaded(multi=[fake]))
        ok,rows=self.read()
        self.assertTrue(ok)
        self.assertEqual((1,0,0,1),(rows[0][2][0],rows[0][2][1],rows[0][2][3],rows[0][2][5]))
        self.assertEqual(2,rows[1][2][1])
        self.assertEqual(0,rows[2][2][0])
        self.assertEqual(0,rows[3][2][0])

    def test_snapshot_and_row_invalidation(self):
        """No unauthorized, stale or superseded read can leak existing outputs."""
        ability=self.install(101,loaded())
        arrays=[UCArray() for _ in range(4)]
        self.assertTrue(self.read(arrays=arrays)[0])
        self.fixture.allowed=[]
        self.assertEqual((False,[]),self.read(arrays=arrays))
        self.fixture.allowed=[21]
        self.assertEqual((False,[]),self.read(index=41,arrays=arrays))
        ability.GetMyTemplate.return_value=None
        missing=self.read()[1][0]
        self.assertEqual([0]*10+[12,4,1],missing[1])
        self.assertEqual([0]*10+[1,1,1],missing[2])
        self.assertEqual([201],self.sources)
        ability.GetMyTemplate.return_value=loaded()
        # First pass reads valid ability; second pass advances history on weapon read.
        def advance():
            """Invalidate the snapshot during the new reader's source lookup."""
            self.fixture.history.index+=1
            return self.weapon
        self.item.GetMyTemplate.side_effect=advance
        self.assertEqual((False,[]),self.read(arrays=arrays))
        self.assertTrue(all(not a for a in arrays))
        self.item.GetMyTemplate.side_effect=None
        self.fixture.enemy.Abilities.append(self.fixture.enemy.Abilities[0])
        self.assertEqual((False,[]),self.read())
        self.fixture.enemy.Abilities=UCArray([NS(ObjectID=i) for i in range(129)])
        self.assertEqual((False,[]),self.read())

    def test_observational_boundary(self):
        """No effective range, target evaluation, status creation or action readiness."""
        source=CHECKS.without_comments(SOURCE.read_text(encoding="utf-8-sig"))
        body=source[source.index("function int PoisonWorldEffectStatus("):]
        for forbidden in ("GetItemRange(", "GetItemRadius(", "GetTargetRadius(",
                          "GetCursorRangeMeters(", "GetValidTilesForLocation(",
                          "CreatePoisonedStatusEffect(", "GetTileEnteredEffects(",
                          "GetTileDataNumTurns(", "GetActiveTargetRadiusScalar(",
                          "CanActivateAbility(", "SubmitGameState(", "NumActionPoints("):
            self.assertNotIn(forbidden,body)


@unittest.skipUnless(os.environ.get("APX_SDK_SOURCE_ROOT"), "Private SDK required")
class PoisonFieldSDKContracts(unittest.TestCase):
    """Check stock declarations and formulas in supplied SDK, not a game run."""

    def test_native_nominal_contract(self):
        """Verify field class default, cursor units, additive radius and status source."""
        root=CHECKS.find_sdk_root(Path(os.environ["APX_SDK_SOURCE_ROOT"]))/"XComGame/Classes"
        def read(name):
            """Read the actual private native source without publishing it."""
            return (root/(name+".uc")).read_text(encoding="utf-8-sig",errors="replace")
        poison=read("X2Effect_ApplyPoisonToWorld")
        self.assertIn("return default.Duration",function_body(poison,"GetTileDataNumTurns"))
        self.assertIn("InitialTileData.NumTurns = GetTileDataNumTurns()",poison)
        rad=read("X2AbilityMultiTarget_Radius")
        self.assertIn("If bUseWeaponRadius is true, this value is added on.",rad)
        self.assertIn("Meters!",read("X2AbilityMultiTarget_Cylinder"))
        self.assertIn("UNITSTOMETERS(\x60TILESTOUNITS(RangeInTiles))",read("X2AbilityTarget_Cursor"))
        world=read("XComWorldData")
        for declaration in ("WORLD_StepSize = 96.0f","WORLD_UNITS_TO_METERS_MULTIPLIER = 0.015625f",
                            "WORLD_Melee_Range_Meters = 2.375f"):
            self.assertIn(declaration,world)
        stock=function_body(read("X2Ability_Viper"),"CreatePoisonSpitAbility")
        for fact in ("X2Effect_ApplyPoisonToWorld","CreatePoisonedStatusEffect",
                     "bUseWeaponRadius = true","bRestrictToWeaponRange = true"):
            self.assertIn(fact,stock)
        glob=function_body(read("X2Item_DefaultGrenades"),"CreatePoisonSpitGlob")
        self.assertIn("Template.iRange = 12",glob)
        self.assertIn("Template.iRadius = 4",glob)
        status=function_body(read("X2StatusEffects"),"CreatePoisonedStatusEffect")
        self.assertIn("BuildPersistentEffect(default.POISONED_TURNS",status)
        self.assertIn("DamageTypes.AddItem('Poison')",status)


if __name__ == "__main__":
    unittest.main()
