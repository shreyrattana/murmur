// 3D take-apart models. Each model is built from labelled parts that can explode outward.
import * as THREE from './vendor/three.module.js';
import { OrbitControls } from './vendor/OrbitControls.js';
import { CSS2DRenderer, CSS2DObject } from './vendor/CSS2DRenderer.js';

const V = (x, y, z) => new THREE.Vector3(x, y, z);
function mat(color, o = {}) {
  return new THREE.MeshStandardMaterial({ color, metalness: o.metal ?? 0.35, roughness: o.rough ?? 0.45,
    transparent: o.opacity != null, opacity: o.opacity ?? 1, side: o.side ?? THREE.FrontSide,
    emissive: o.glow ?? 0x000000, emissiveIntensity: o.glowI ?? 0, depthWrite: o.opacity == null || o.opacity > 0.5 });
}
const mesh = (geo, m, pos, rot) => { const x = new THREE.Mesh(geo, m); if (pos) x.position.copy(pos); if (rot) x.rotation.set(...rot); return x; };
const grp = (...kids) => { const g = new THREE.Group(); kids.forEach((k) => g.add(k)); return g; };

// ------------------------------------------------------------------ models
const MODELS = {
  engine: {
    title: 'Inside a car engine (one cylinder)',
    build() {
      const steel = 0xB8BEC8, dark = 0x5A606C;
      const block = mesh(new THREE.CylinderGeometry(0.62, 0.62, 1.9, 48, 1, true), mat(0x8FA3B8, { opacity: 0.22, side: THREE.DoubleSide, metal: .6 }), V(0, 0.55, 0));
      const head = mesh(new THREE.BoxGeometry(1.7, 0.42, 1.5), mat(dark, { metal: .7 }), V(0, 1.72, 0));
      const piston = grp(mesh(new THREE.CylinderGeometry(0.56, 0.56, 0.55, 48), mat(steel, { metal: .8, rough: .3 })),
        ...[0.14, 0.04, -0.06].map((y) => mesh(new THREE.TorusGeometry(0.565, 0.012, 8, 48), mat(0x333840), V(0, y, 0), [Math.PI / 2, 0, 0])));
      const rod = mesh(new THREE.BoxGeometry(0.16, 1.3, 0.12), mat(0x9AA4B0, { metal: .8 }));
      const crank = grp(
        mesh(new THREE.CylinderGeometry(0.12, 0.12, 1.6, 24), mat(steel, { metal: .9 }), V(0, 0, 0), [Math.PI / 2, 0, 0]),
        mesh(new THREE.BoxGeometry(0.3, 0.75, 0.14), mat(0x7D8794, { metal: .8 }), V(0, 0.22, 0.2)),
        mesh(new THREE.BoxGeometry(0.3, 0.75, 0.14), mat(0x7D8794, { metal: .8 }), V(0, 0.22, -0.2)),
        mesh(new THREE.CylinderGeometry(0.42, 0.42, 0.14, 32, 1, false, Math.PI * 0.6, Math.PI * 0.8), mat(0x6B7480, { metal: .8 }), V(0, 0, 0.2), [Math.PI / 2, 0, 0]),
        mesh(new THREE.CylinderGeometry(0.08, 0.08, 0.42, 16), mat(steel), V(0, 0.45, 0), [Math.PI / 2, 0, 0]));
      const plug = grp(mesh(new THREE.CylinderGeometry(0.06, 0.06, 0.5, 16), mat(0xEDEDED, { metal: .1 })),
        mesh(new THREE.CylinderGeometry(0.1, 0.1, 0.16, 6), mat(0xC0C4CC, { metal: .9 }), V(0, -0.12, 0)));
      const spark = new THREE.PointLight(0x9FD8FF, 0, 3);
      plug.add(spark);
      const valve = (color) => grp(mesh(new THREE.CylinderGeometry(0.035, 0.035, 0.8, 12), mat(steel)),
        mesh(new THREE.CylinderGeometry(0.2, 0.06, 0.07, 24), mat(color, { metal: .7 }), V(0, -0.4, 0)));
      const intake = valve(0x6CC8FF), exhaust = valve(0xFF8A5A);
      const parts = [
        { id: 'block', label: 'Cylinder', detail: 'The tube the piston slides up and down in.', obj: block, dir: V(0, 0, -1.6) },
        { id: 'head', label: 'Cylinder head', detail: 'Seals the top and holds the valves and spark plug.', obj: head, dir: V(0, 1.5, 0) },
        { id: 'piston', label: 'Piston', detail: 'Pushed down hard when the fuel burns.', obj: piston, dir: V(0, 0, 1.6) },
        { id: 'rod', label: 'Connecting rod', detail: 'Links the piston to the crankshaft.', obj: rod, dir: V(0, 0, 2.4) },
        { id: 'crank', label: 'Crankshaft', detail: 'Turns the up-and-down push into spinning.', obj: crank, dir: V(0, -1.3, 0) },
        { id: 'plug', label: 'Spark plug', detail: 'Makes the spark that ignites the fuel.', obj: plug, dir: V(0, 2.6, 0) },
        { id: 'intake', label: 'Intake valve', detail: 'Lets air and fuel in.', obj: intake, dir: V(-0.9, 2.0, 0) },
        { id: 'exhaust', label: 'Exhaust valve', detail: 'Lets burnt gas out.', obj: exhaust, dir: V(0.9, 2.0, 0) },
      ];
      const home = { plug: V(0, 2.05, 0), intake: V(-0.38, 1.95, 0), exhaust: V(0.38, 1.95, 0), crank: V(0, -1.05, 0) };
      return {
        parts, home,
        update(t, e, P) {
          const phi = t * 2.2, rc = 0.42, L = 1.35;
          const pinX = rc * Math.sin(phi), pinY = rc * Math.cos(phi);
          const py = pinY + Math.sqrt(L * L - pinX * pinX) - 1.05 + 0.02;
          P.piston.obj.position.y = py + P.piston.dir.y * e; P.piston.obj.position.z = P.piston.dir.z * e;
          P.crank.obj.rotation.z = -phi;
          const cx = pinX, cy = -1.05 + pinY;
          P.rod.obj.position.set((cx) / 2, (cy + py) / 2, P.rod.dir.z * e);
          P.rod.obj.rotation.z = Math.atan2(cx, py - cy);
          const cyc = ((phi % (4 * Math.PI)) + 4 * Math.PI) % (4 * Math.PI);
          const open = (a, b) => (cyc > a && cyc < b ? Math.sin(((cyc - a) / (b - a)) * Math.PI) * 0.14 : 0);
          P.intake.obj.position.y = home.intake.y - open(0, Math.PI) + P.intake.dir.y * e;
          P.exhaust.obj.position.y = home.exhaust.y - open(3 * Math.PI, 4 * Math.PI) + P.exhaust.dir.y * e;
          spark.intensity = cyc > 1.95 * Math.PI && cyc < 2.15 * Math.PI ? 6 : 0;
        },
      };
    },
    steps: [
      { say: 'This is one cylinder of a car engine. Most cars have four or more of these working together.', focus: null, explode: 0 },
      { say: 'The piston slides up and down inside the cylinder, about forty times a second at highway speed.', focus: 'piston', explode: 0 },
      { say: 'First, the intake valve opens and the falling piston sucks in air and fuel.', focus: 'intake', explode: 0 },
      { say: 'Then the piston rises and squeezes that mixture, and the spark plug fires. The burning gas shoves the piston down hard.', focus: 'plug', explode: 0 },
      { say: 'Next, the exhaust valve opens and the rising piston pushes the burnt gas out. Then it all repeats.', focus: 'exhaust', explode: 0 },
      { say: 'The connecting rod and crankshaft turn that up and down push into spinning, which turns the wheels.', focus: 'crank', explode: 0 },
      { say: 'Here it is taken apart, so you can see every piece. Drag to spin it around.', focus: null, explode: 1 },
    ],
  },

  motor: {
    title: 'Inside an electric motor',
    build() {
      const housing = mesh(new THREE.CylinderGeometry(1.15, 1.15, 1.8, 48, 1, true), mat(0x8FA3B8, { opacity: 0.18, side: THREE.DoubleSide }), null, [Math.PI / 2, 0, 0]);
      const magN = mesh(new THREE.CylinderGeometry(1.0, 1.0, 1.4, 32, 1, true, -Math.PI * 0.3, Math.PI * 0.6), mat(0xFF5A5A, { side: THREE.DoubleSide, metal: .2 }), null, [Math.PI / 2, 0, 0]);
      const magS = mesh(new THREE.CylinderGeometry(1.0, 1.0, 1.4, 32, 1, true, Math.PI * 0.7, Math.PI * 0.6), mat(0x4D8DFF, { side: THREE.DoubleSide, metal: .2 }), null, [Math.PI / 2, 0, 0]);
      const rotor = new THREE.Group();
      rotor.add(mesh(new THREE.CylinderGeometry(0.07, 0.07, 3.0, 16), mat(0xC9CED6, { metal: .9 }), V(0, 0, 0.3), [Math.PI / 2, 0, 0]));
      for (let i = 0; i < 3; i++) {
        const a = (i / 3) * Math.PI * 2, arm = new THREE.Group();
        arm.add(mesh(new THREE.BoxGeometry(0.62, 0.16, 1.1), mat(0x8A919C, { metal: .8 }), V(0.36, 0, 0)));
        arm.add(mesh(new THREE.BoxGeometry(0.16, 0.55, 1.1), mat(0x8A919C, { metal: .8 }), V(0.72, 0, 0)));
        for (let k = 0; k < 6; k++) arm.add(mesh(new THREE.TorusGeometry(0.16, 0.035, 8, 24), mat(0xD9822B, { metal: .9, rough: .3 }), V(0.3 + k * 0.05, 0, 0), [0, Math.PI / 2, 0]));
        arm.rotation.z = a; rotor.add(arm);
      }
      const comm = grp(
        mesh(new THREE.CylinderGeometry(0.2, 0.2, 0.3, 24, 1, false, 0.1, Math.PI - 0.2), mat(0xE09A3A, { metal: .95, rough: .25 }), null, [Math.PI / 2, 0, 0]),
        mesh(new THREE.CylinderGeometry(0.2, 0.2, 0.3, 24, 1, false, Math.PI + 0.1, Math.PI - 0.2), mat(0xE09A3A, { metal: .95, rough: .25 }), null, [Math.PI / 2, 0, 0]));
      const brushes = grp(mesh(new THREE.BoxGeometry(0.22, 0.14, 0.2), mat(0x2E2E33, { metal: .1, rough: .9 }), V(0.32, 0, 0)),
        mesh(new THREE.BoxGeometry(0.22, 0.14, 0.2), mat(0x2E2E33, { metal: .1, rough: .9 }), V(-0.32, 0, 0)));
      const parts = [
        { id: 'housing', label: 'Case', detail: 'Holds everything in line.', obj: housing, dir: V(0, 1.8, 0) },
        { id: 'magnets', label: 'Permanent magnets', detail: 'A north and a south pole make a steady magnetic field.', obj: grp(magN, magS), dir: V(0, 0, -1.8) },
        { id: 'rotor', label: 'Rotor coils', detail: 'Copper wire that becomes an electromagnet.', obj: rotor, dir: V(0, 0, 1.2) },
        { id: 'comm', label: 'Commutator', detail: 'Flips the current every half turn.', obj: comm, dir: V(0, 0, 2.6) },
        { id: 'brushes', label: 'Brushes', detail: 'Feed electricity into the spinning part.', obj: brushes, dir: V(0, -1.2, 2.6) },
      ];
      return {
        parts, home: { comm: V(0, 0, 1.35), brushes: V(0, 0, 1.35) },
        update(t, e, P) { const a = t * 3; P.rotor.obj.rotation.z = a; P.comm.obj.rotation.z = a; },
      };
    },
    steps: [
      { say: 'This is a simple electric motor, like the ones in fans, drills and toy cars.', focus: null, explode: 0 },
      { say: 'Two permanent magnets sit on the outside, one north and one south, making a steady magnetic field.', focus: 'magnets', explode: 0 },
      { say: 'In the middle are coils of copper wire. When current flows through them, they become electromagnets.', focus: 'rotor', explode: 0 },
      { say: 'The magnets push and pull on those coils, so the rotor starts to turn.', focus: 'rotor', explode: 0 },
      { say: 'The brushes carry electricity into the spinning part through the commutator.', focus: 'brushes', explode: 0 },
      { say: 'The commutator flips the current every half turn, so the push always goes the same way and it keeps spinning.', focus: 'comm', explode: 0 },
      { say: 'And here it is taken apart.', focus: null, explode: 1 },
    ],
  },

  atom: {
    title: 'Inside an atom (carbon)',
    build() {
      const protons = new THREE.Group(), neutrons = new THREE.Group();
      const pts = [];
      for (let i = 0; i < 12; i++) { const phi = Math.acos(1 - 2 * (i + 0.5) / 12), th = Math.PI * (1 + Math.sqrt(5)) * i; pts.push(V(Math.cos(th) * Math.sin(phi), Math.sin(th) * Math.sin(phi), Math.cos(phi)).multiplyScalar(0.22)); }
      pts.forEach((p, i) => (i % 2 ? neutrons : protons).add(mesh(new THREE.SphereGeometry(0.15, 24, 16), mat(i % 2 ? 0xB8BCC6 : 0xFF5A5A, { metal: .1, rough: .35 }), p)));
      const shell = (r) => mesh(new THREE.TorusGeometry(r, 0.008, 8, 128), mat(0x6CC8FF, { opacity: 0.45, glow: 0x6CC8FF, glowI: .6 }));
      const inner = grp(shell(0.9)), outer = grp(shell(1.7));
      inner.rotation.x = 1.1; outer.rotation.x = 1.3; outer.rotation.y = 0.5;
      const eMat = mat(0x6CC8FF, { glow: 0x6CC8FF, glowI: 1.2 });
      const electrons = [];
      [[inner, 0.9, 2], [outer, 1.7, 4]].forEach(([g, r, n]) => { for (let i = 0; i < n; i++) { const e = mesh(new THREE.SphereGeometry(0.07, 16, 12), eMat); e.userData = { r, a: (i / n) * Math.PI * 2 }; g.add(e); electrons.push(e); } });
      const parts = [
        { id: 'protons', label: 'Protons (+)', detail: '6 protons. Their number decides which element it is.', obj: protons, dir: V(-0.9, 0.5, 0) },
        { id: 'neutrons', label: 'Neutrons', detail: '6 neutrons. No charge, they add mass and hold the nucleus together.', obj: neutrons, dir: V(0.9, -0.5, 0) },
        { id: 'inner', label: 'Inner shell', detail: 'Holds up to 2 electrons.', obj: inner, dir: V(0, 0, 0) },
        { id: 'outer', label: 'Outer shell', detail: 'Carbon has 4 here, which is why it bonds so easily.', obj: outer, dir: V(0, 0, 0) },
      ];
      return {
        parts,
        update(t, e, P) {
          electrons.forEach((el, i) => { const a = el.userData.a + t * (el.userData.r < 1 ? 1.6 : 0.9); el.position.set(Math.cos(a) * el.userData.r, Math.sin(a) * el.userData.r, 0); });
          P.inner.obj.scale.setScalar(1 + e * 0.5); P.outer.obj.scale.setScalar(1 + e * 0.5);
        },
      };
    },
    steps: [
      { say: 'This is a carbon atom. Almost all of its mass is packed into the tiny nucleus in the middle.', focus: null, explode: 0 },
      { say: 'The nucleus has six protons, each with a positive charge. Six protons is what makes it carbon.', focus: 'protons', explode: 0.4 },
      { say: 'It also has six neutrons. They have no charge, but they help hold the nucleus together.', focus: 'neutrons', explode: 0.4 },
      { say: 'Negative electrons zip around the nucleus in shells. The inner shell holds two.', focus: 'inner', explode: 0 },
      { say: 'The outer shell has four electrons. It wants eight, so carbon loves to share electrons and form bonds.', focus: 'outer', explode: 0 },
      { say: 'In a real atom the electrons are much farther away. If the nucleus were a marble, the atom would be the size of a stadium.', focus: null, explode: 1 },
    ],
  },

  cell: {
    title: 'Inside an animal cell',
    build() {
      const membrane = mesh(new THREE.SphereGeometry(2, 64, 48, 0, Math.PI * 1.5), mat(0x8FE3C0, { opacity: 0.16, side: THREE.DoubleSide, metal: 0, rough: .2 }));
      const nucleus = grp(mesh(new THREE.SphereGeometry(0.7, 48, 32), mat(0x8A6BFF, { opacity: 0.85, metal: .1, rough: .5 })),
        mesh(new THREE.SphereGeometry(0.25, 24, 16), mat(0x4B2FB8, { metal: .1 }), V(0.15, 0.1, 0.45)));
      const mito = new THREE.Group();
      [[1.2, -0.6, 0.6, 0.4], [-1.1, -0.7, 0.5, -0.6], [0.3, 1.2, -0.7, 1.1]].forEach(([x, y, z, r]) =>
        mito.add(mesh(new THREE.CapsuleGeometry(0.17, 0.5, 8, 16), mat(0xFF8A3D, { metal: .1, rough: .4 }), V(x, y, z), [r, 0.5, r])));
      const er = new THREE.Group();
      for (let i = 0; i < 4; i++) er.add(mesh(new THREE.TorusGeometry(0.95 + i * 0.13, 0.035, 8, 64, Math.PI * 1.1), mat(0x5EC8E6, { metal: .1 }), V(0, 0, 0), [0.4, 0.3 + i * 0.05, -0.6]));
      const golgi = new THREE.Group();
      for (let i = 0; i < 5; i++) golgi.add(mesh(new THREE.TorusGeometry(0.45 - i * 0.04, 0.05, 8, 32, Math.PI), mat(0xFFC857, { metal: .1 }), V(-1.05, 0.55 + i * 0.12, 0.6), [Math.PI / 2, 0, 0.3]));
      const ribo = new THREE.Group();
      for (let i = 0; i < 70; i++) { const v = V(Math.random() - .5, Math.random() - .5, Math.random() - .5).normalize().multiplyScalar(0.9 + Math.random() * 0.9); ribo.add(mesh(new THREE.SphereGeometry(0.035, 8, 6), mat(0xE8E8F0), v)); }
      const parts = [
        { id: 'membrane', label: 'Cell membrane', detail: 'A thin skin that controls what gets in and out.', obj: membrane, dir: V(0, 0, -1.5) },
        { id: 'nucleus', label: 'Nucleus', detail: 'Holds the DNA, the instructions for the cell.', obj: nucleus, dir: V(0, 0, 0) },
        { id: 'mito', label: 'Mitochondria', detail: 'Turn food and oxygen into usable energy.', obj: mito, dir: V(0, 0, 1.2) },
        { id: 'er', label: 'Endoplasmic reticulum', detail: 'Folds proteins and moves them around.', obj: er, dir: V(1.4, 0.6, 0.6) },
        { id: 'golgi', label: 'Golgi apparatus', detail: 'Packs proteins and ships them out.', obj: golgi, dir: V(-1.0, 0.7, 0.9) },
        { id: 'ribo', label: 'Ribosomes', detail: 'Tiny machines that build proteins.', obj: ribo, dir: V(0, -1.0, 0.8) },
      ];
      return { parts, update(t, e, P) { P.mito.obj.rotation.y = t * 0.1; } };
    },
    steps: [
      { say: 'This is an animal cell, cut open so you can see inside. Your body has about thirty trillion of them.', focus: null, explode: 0 },
      { say: 'The membrane is a thin, oily skin around the cell. It decides what gets in and what stays out.', focus: 'membrane', explode: 0 },
      { say: 'The nucleus is the control centre. It holds the DNA, the instructions for building and running the cell.', focus: 'nucleus', explode: 0 },
      { say: 'Ribosomes read copies of those instructions and build proteins.', focus: 'ribo', explode: 0 },
      { say: 'The endoplasmic reticulum folds and carries those proteins, and the Golgi apparatus packs them up and ships them out.', focus: 'golgi', explode: 0.3 },
      { say: 'Mitochondria are the power plants. They turn sugar and oxygen into energy the cell can use.', focus: 'mito', explode: 0.3 },
      { say: 'Here are all the parts pulled apart.', focus: null, explode: 1 },
    ],
  },

  earth: {
    title: 'Inside the Earth',
    build() {
      const shell = (r, c, o = {}) => mesh(new THREE.SphereGeometry(r, 64, 48, Math.PI * 0.25, Math.PI * 1.5), mat(c, { side: THREE.DoubleSide, metal: .05, rough: .7, ...o }));
      const cap = (r, c) => grp(mesh(new THREE.CircleGeometry(r, 64, 0, Math.PI), mat(c, { side: THREE.DoubleSide, metal: 0, rough: .8 }), null, [0, Math.PI * 0.25, Math.PI / 2]),
        mesh(new THREE.CircleGeometry(r, 64, 0, Math.PI), mat(c, { side: THREE.DoubleSide, metal: 0, rough: .8 }), null, [0, -Math.PI * 0.25, Math.PI / 2]));
      const crust = grp(shell(2, 0x3D7BD9), cap(2, 0x6B5B4B));
      const mantle = grp(shell(1.93, 0xD9542B), cap(1.93, 0xE0682F));
      const outer = grp(shell(1.1, 0xFF9A2E, { glow: 0xFF7A00, glowI: .25 }), cap(1.1, 0xFFA640));
      const inner = mesh(new THREE.SphereGeometry(0.42, 48, 32), mat(0xFFF0B0, { glow: 0xFFD060, glowI: .7, metal: .6 }));
      const parts = [
        { id: 'crust', label: 'Crust', detail: '5–70 km thick. The rocky skin we live on.', obj: crust, dir: V(2.0, 0.4, 0) },
        { id: 'mantle', label: 'Mantle', detail: '2,900 km of hot rock that slowly flows.', obj: mantle, dir: V(1.2, 0.2, 0) },
        { id: 'outer', label: 'Outer core', detail: 'Liquid iron. Its swirling makes Earth’s magnetic field.', obj: outer, dir: V(0.5, 0.1, 0) },
        { id: 'inner', label: 'Inner core', detail: 'Solid iron, about as hot as the Sun’s surface.', obj: inner, dir: V(0, 0, 0) },
      ];
      return { parts, update(t, e, P) {} };
    },
    steps: [
      { say: 'This is the Earth with a slice cut out, so you can see its layers.', focus: null, explode: 0 },
      { say: 'The crust is the thin rocky skin we live on. Under the oceans it is only about five kilometres thick.', focus: 'crust', explode: 0 },
      { say: 'Below it is the mantle, almost three thousand kilometres of hot rock that flows very slowly, which moves the continents.', focus: 'mantle', explode: 0.3 },
      { say: 'The outer core is liquid iron and nickel. As it swirls, it creates Earth’s magnetic field.', focus: 'outer', explode: 0.6 },
      { say: 'At the centre is the inner core. It is around five thousand degrees, but the crushing pressure keeps it solid.', focus: 'inner', explode: 1 },
    ],
  },

  solar: {
    title: 'The solar system',
    build() {
      const sun = mesh(new THREE.SphereGeometry(0.7, 48, 32), mat(0xFFC857, { glow: 0xFFB020, glowI: 1.4, metal: 0 }));
      const light = new THREE.PointLight(0xFFE0A0, 40, 30); sun.add(light);
      const P = [['Mercury', 1.2, 0.06, 0x9A9AA6], ['Venus', 1.6, 0.11, 0xE8C07A], ['Earth', 2.1, 0.12, 0x4D8DFF], ['Mars', 2.6, 0.08, 0xE0603A],
        ['Jupiter', 3.6, 0.34, 0xD8A878], ['Saturn', 4.6, 0.28, 0xE6CF8E], ['Uranus', 5.4, 0.2, 0x8FE3E8], ['Neptune', 6.1, 0.19, 0x4D6BFF]];
      const groups = { inner: new THREE.Group(), giants: new THREE.Group(), ice: new THREE.Group() };
      const planets = [];
      P.forEach(([n, r, s, c], i) => {
        const g = i < 4 ? groups.inner : i < 6 ? groups.giants : groups.ice;
        g.add(mesh(new THREE.TorusGeometry(r, 0.006, 6, 160), mat(0xFFFFFF, { opacity: 0.18 }), null, [Math.PI / 2, 0, 0]));
        const p = mesh(new THREE.SphereGeometry(s, 32, 24), mat(c, { metal: .1, rough: .6 }));
        if (n === 'Saturn') p.add(mesh(new THREE.TorusGeometry(s * 1.7, s * 0.25, 2, 64), mat(0xE6CF8E, { opacity: .6 }), null, [1.2, 0, 0]));
        p.userData = { r, a: i * 1.7, w: 1.6 / Math.pow(r, 1.5) };
        g.add(p); planets.push(p);
      });
      const parts = [
        { id: 'sun', label: 'The Sun', detail: '99.8% of all the mass in the solar system.', obj: sun, dir: V(0, 0, 0) },
        { id: 'inner', label: 'Rocky planets', detail: 'Mercury, Venus, Earth and Mars: small and solid.', obj: groups.inner, dir: V(0, 0, 0) },
        { id: 'giants', label: 'Gas giants', detail: 'Jupiter and Saturn: huge balls of hydrogen and helium.', obj: groups.giants, dir: V(0, 0, 0) },
        { id: 'ice', label: 'Ice giants', detail: 'Uranus and Neptune: cold, with icy water and ammonia.', obj: groups.ice, dir: V(0, 0, 0) },
      ];
      return { parts, cam: V(0, 6, 9), update(t, e, Pp) { planets.forEach((p) => { const a = p.userData.a + t * p.userData.w * 0.6; p.position.set(Math.cos(a) * p.userData.r, 0, Math.sin(a) * p.userData.r); }); } };
    },
    steps: [
      { say: 'This is our solar system. Distances are squeezed a lot so everything fits on screen.', focus: null },
      { say: 'The Sun is a star. It holds almost all the mass, and its gravity keeps everything in orbit.', focus: 'sun' },
      { say: 'Closest in are the four rocky planets: Mercury, Venus, Earth and Mars.', focus: 'inner' },
      { say: 'Then come the gas giants, Jupiter and Saturn. Jupiter is so big that over a thousand Earths could fit inside.', focus: 'giants' },
      { say: 'Farthest out are the ice giants, Uranus and Neptune. Notice the outer planets move much more slowly.', focus: 'ice' },
    ],
  },

  pc: {
    title: 'Inside a desktop PC',
    build() {
      const box = (w, h, d, c, o) => mesh(new THREE.BoxGeometry(w, h, d), mat(c, o));
      const caseG = grp(box(2.2, 2.6, 2.4, 0x2A2E36, { opacity: 0.16, side: THREE.DoubleSide }));
      const mobo = grp(box(0.05, 2.0, 1.9, 0x1F6B4A, { metal: .3, rough: .6 }));
      const cpu = grp(box(0.06, 0.35, 0.35, 0xC9CED6, { metal: .9 }),
        mesh(new THREE.CylinderGeometry(0.3, 0.3, 0.12, 32), mat(0x3A3F48, { metal: .5 }), V(0.12, 0, 0), [0, 0, Math.PI / 2]));
      const ram = grp(box(0.25, 0.7, 0.04, 0x2B2F3A, { metal: .5 }), box(0.25, 0.7, 0.04, 0x2B2F3A, { metal: .5 }));
      ram.children[0].position.z = -0.05; ram.children[1].position.z = 0.05;
      const gpu = grp(box(0.5, 0.25, 1.5, 0x30343E, { metal: .6 }),
        mesh(new THREE.CylinderGeometry(0.22, 0.22, 0.05, 32), mat(0x5EE6A8, { glow: 0x5EE6A8, glowI: .5 }), V(0, -0.14, 0.35)),
        mesh(new THREE.CylinderGeometry(0.22, 0.22, 0.05, 32), mat(0x5EE6A8, { glow: 0x5EE6A8, glowI: .5 }), V(0, -0.14, -0.35)));
      const psu = grp(box(1.0, 0.55, 0.9, 0x1B1D22, { metal: .5 }));
      const ssd = grp(box(0.05, 0.12, 0.45, 0x6C5CE7, { metal: .4 }));
      const parts = [
        { id: 'case', label: 'Case', detail: 'Holds everything and moves air through it.', obj: caseG, dir: V(0, 0, -2.4) },
        { id: 'mobo', label: 'Motherboard', detail: 'The main circuit board that connects every part.', obj: mobo, dir: V(-1.6, 0, 0) },
        { id: 'cpu', label: 'CPU', detail: 'The brain: runs billions of instructions a second.', obj: cpu, dir: V(-0.4, 1.6, 0) },
        { id: 'ram', label: 'RAM', detail: 'Fast short-term memory for what’s running now.', obj: ram, dir: V(-0.3, 1.4, 1.2) },
        { id: 'gpu', label: 'Graphics card', detail: 'Draws images; thousands of small cores at once.', obj: gpu, dir: V(1.0, -0.2, 1.4) },
        { id: 'ssd', label: 'SSD', detail: 'Long-term storage that keeps files when off.', obj: ssd, dir: V(-0.6, -0.6, 1.6) },
        { id: 'psu', label: 'Power supply', detail: 'Turns wall power into the voltages parts need.', obj: psu, dir: V(0.4, -1.4, 0) },
      ];
      const home = { mobo: V(-0.95, 0.15, 0), cpu: V(-0.86, 0.55, 0.1), ram: V(-0.8, 0.55, 0.65), gpu: V(-0.5, -0.25, 0.1), ssd: V(-0.88, -0.65, 0.5), psu: V(0.45, -1.0, -0.6) };
      return { parts, home, update() {} };
    },
    steps: [
      { say: 'This is a desktop computer with the side made see-through.', focus: null, explode: 0 },
      { say: 'The motherboard is the big circuit board that every other part plugs into.', focus: 'mobo', explode: 0 },
      { say: 'The CPU is the brain. It runs billions of simple instructions every second, and the fan on top keeps it cool.', focus: 'cpu', explode: 0.3 },
      { say: 'RAM is fast short-term memory. It holds whatever you are working on right now, and it forgets everything when you power off.', focus: 'ram', explode: 0.3 },
      { say: 'The SSD is long-term storage. Your files and programs stay there even when the computer is off.', focus: 'ssd', explode: 0.5 },
      { say: 'The graphics card draws everything you see. It has thousands of small cores working at the same time.', focus: 'gpu', explode: 0.6 },
      { say: 'And the power supply turns electricity from the wall into the steady voltages all these parts need.', focus: 'psu', explode: 1 },
    ],
  },

  eye: {
    title: 'Inside the human eye',
    build() {
      const sclera = mesh(new THREE.SphereGeometry(1.5, 64, 48, Math.PI * 0.15, Math.PI * 1.7), mat(0xF2EEE8, { side: THREE.DoubleSide, metal: 0, rough: .6 }), null, [0, Math.PI / 2, 0]);
      const retina = mesh(new THREE.SphereGeometry(1.43, 64, 48, Math.PI * 0.6, Math.PI * 0.8, 0.5, Math.PI - 1.0), mat(0xE0607A, { side: THREE.DoubleSide, metal: 0, glow: 0x802030, glowI: .3 }), null, [0, -Math.PI / 2, 0]);
      const corneaPts = []; for (let i = 0; i <= 20; i++) { const a = (i / 20) * 0.75; corneaPts.push(new THREE.Vector2(Math.sin(a) * 0.95, Math.cos(a) * 0.95 - 0.7)); }
      const cornea = mesh(new THREE.LatheGeometry(corneaPts, 48), mat(0xBFE8FF, { opacity: 0.3, side: THREE.DoubleSide, metal: .2, rough: .05 }), V(0, 0, 1.25), [Math.PI / 2, 0, 0]);
      const iris = mesh(new THREE.RingGeometry(0.22, 0.62, 48), mat(0x3E7BD9, { side: THREE.DoubleSide, metal: .2, glow: 0x1E4BA9, glowI: .4 }), V(0, 0, 1.18));
      const lens = mesh(new THREE.SphereGeometry(0.5, 48, 32), mat(0xE8F6FF, { opacity: 0.5, metal: .1, rough: .05 }), V(0, 0, 0.92));
      lens.scale.set(1, 1, 0.45);
      const nerve = mesh(new THREE.CylinderGeometry(0.22, 0.26, 1.4, 24), mat(0xF2D27A, { metal: 0, rough: .7 }), V(0.25, -0.1, -1.95), [Math.PI / 2, 0, 0]);
      const parts = [
        { id: 'cornea', label: 'Cornea', detail: 'Clear front window; does most of the focusing.', obj: cornea, dir: V(0, 0, 1.4) },
        { id: 'iris', label: 'Iris and pupil', detail: 'Coloured muscle that sizes the pupil hole.', obj: iris, dir: V(0, 0, 1.0) },
        { id: 'lens', label: 'Lens', detail: 'Changes shape to focus near or far.', obj: lens, dir: V(0, 0, 0.6) },
        { id: 'retina', label: 'Retina', detail: 'Light-sensing cells: rods and cones.', obj: retina, dir: V(0, 0, -0.8) },
        { id: 'nerve', label: 'Optic nerve', detail: 'Carries the signals to your brain.', obj: nerve, dir: V(0, 0, -1.4) },
        { id: 'sclera', label: 'Sclera', detail: 'The tough white outer wall.', obj: sclera, dir: V(0, 1.6, 0) },
      ];
      return { parts, cam: V(4.5, 1.5, 3.5), update() {} };
    },
    steps: [
      { say: 'This is a human eye, cut open on one side.', focus: null, explode: 0 },
      { say: 'Light first passes through the cornea, the clear dome at the front. It does most of the bending of light.', focus: 'cornea', explode: 0 },
      { say: 'The coloured iris is a muscle. It makes the pupil bigger in the dark and smaller in bright light.', focus: 'iris', explode: 0 },
      { say: 'Behind it, the lens changes shape to focus on things near or far.', focus: 'lens', explode: 0.3 },
      { say: 'The image lands on the retina at the back, which is covered in light-sensing cells called rods and cones. The image is actually upside down.', focus: 'retina', explode: 0.5 },
      { say: 'The optic nerve carries those signals to your brain, which flips the picture the right way up.', focus: 'nerve', explode: 1 },
    ],
  },

  dna: {
    title: 'DNA, the double helix',
    build() {
      const turns = 3, height = 4.2, R = 0.75, N = 30;
      const helix = (off) => new THREE.CatmullRomCurve3(Array.from({ length: 120 }, (_, i) => { const t = i / 119, a = t * turns * Math.PI * 2 + off; return V(Math.cos(a) * R, t * height - height / 2, Math.sin(a) * R); }));
      const s1 = mesh(new THREE.TubeGeometry(helix(0), 300, 0.07, 12), mat(0x6CC8FF, { glow: 0x2A6FA8, glowI: .4 }));
      const s2 = mesh(new THREE.TubeGeometry(helix(Math.PI), 300, 0.07, 12), mat(0xA79BFF, { glow: 0x5A4BB8, glowI: .4 }));
      const at = new THREE.Group(), gc = new THREE.Group(), halves = [];
      const col = { A: 0xFF6B5A, T: 0xFFC857, G: 0x5EE6A8, C: 0x4D8DFF };
      for (let i = 0; i < N; i++) {
        const t = (i + 0.5) / N, a = t * turns * Math.PI * 2, y = t * height - height / 2;
        const pair = [['A', 'T'], ['T', 'A'], ['G', 'C'], ['C', 'G']][(i * 7) % 4];
        const g = pair[0] === 'A' || pair[0] === 'T' ? at : gc;
        [0, 1].forEach((side) => {
          const ang = a + side * Math.PI;
          const m = mesh(new THREE.CylinderGeometry(0.045, 0.045, R * 0.95, 10), mat(col[pair[side]], { metal: .1, rough: .4 }));
          const mid = V(Math.cos(ang) * R * 0.5, y, Math.sin(ang) * R * 0.5);
          m.position.copy(mid); m.lookAt(V(0, y, 0)); m.rotateX(Math.PI / 2);
          m.userData = { base: mid.clone(), side };
          g.add(m); halves.push(m);
        });
      }
      const strands = grp(s1, s2);
      const parts = [
        { id: 'backbone', label: 'Sugar-phosphate backbone', detail: 'The two twisted rails of the ladder.', obj: strands, dir: V(0, 0, 0) },
        { id: 'at', label: 'A–T base pairs', detail: 'Adenine always pairs with thymine.', obj: at, dir: V(0, 0, 0) },
        { id: 'gc', label: 'G–C base pairs', detail: 'Guanine always pairs with cytosine.', obj: gc, dir: V(0, 0, 0) },
      ];
      return {
        parts, cam: V(0, 0.5, 7),
        update(t, e, P) {
          s1.position.x = -e * 1.1; s2.position.x = e * 1.1;
          halves.forEach((h) => { h.position.x = h.userData.base.x + (h.userData.side ? 1 : -1) * e * 1.1; });
          P.backbone.obj.parent.rotation.y = t * 0.25;
        },
      };
    },
    steps: [
      { say: 'This is DNA, the molecule that stores the instructions for every living thing.', focus: null, explode: 0 },
      { say: 'It is shaped like a twisted ladder. The two rails are the sugar-phosphate backbone.', focus: 'backbone', explode: 0 },
      { say: 'The rungs are pairs of bases. Adenine always pairs with thymine.', focus: 'at', explode: 0 },
      { say: 'And guanine always pairs with cytosine. The order of these letters is the genetic code.', focus: 'gc', explode: 0 },
      { say: 'When a cell divides, the ladder unzips down the middle, and each half is used as a template to build a new copy.', focus: null, explode: 1 },
    ],
  },
};

export const MODEL_IDS = Object.keys(MODELS);

export class ModelView {
  constructor(stage, p) {
    const def = MODELS[p.model] || MODELS.engine;
    this.def = def;
    this.stage = stage;
    const W = stage.clientWidth, H = stage.clientHeight;
    this.renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    this.renderer.setPixelRatio(window.devicePixelRatio || 1);
    this.renderer.setSize(W, H);
    this.renderer.setClearColor(0x000000, 0);
    this.renderer.domElement.className = 'm3-canvas';
    stage.appendChild(this.renderer.domElement);
    this.labels = new CSS2DRenderer();
    this.labels.setSize(W, H);
    Object.assign(this.labels.domElement.style, { position: 'absolute', inset: '0', pointerEvents: 'none' });
    stage.appendChild(this.labels.domElement);
    this.side = document.createElement('div');
    this.side.className = 'm3-side';
    this.side.style.display = 'none';
    stage.appendChild(this.side);

    this.scene = new THREE.Scene();
    this.scene.add(new THREE.HemisphereLight(0xDDE6FF, 0x1A1C24, 1.1));
    const key = new THREE.DirectionalLight(0xFFFFFF, 2.2); key.position.set(4, 6, 5); this.scene.add(key);
    const rim1 = new THREE.DirectionalLight(0x5EE6A8, 1.2); rim1.position.set(-5, 2, -4); this.scene.add(rim1);
    const rim2 = new THREE.DirectionalLight(0xA79BFF, 1.0); rim2.position.set(5, -2, -5); this.scene.add(rim2);

    this.camera = new THREE.PerspectiveCamera(40, W / H, 0.05, 200);
    this.root = new THREE.Group();
    this.scene.add(this.root);
    this.model = def.build();
    this.P = {};
    for (const part of this.model.parts) {
      const home = (this.model.home && this.model.home[part.id]) || part.obj.position.clone();
      part.base = home.clone();
      part.obj.position.copy(home);
      this.root.add(part.obj);
      this.P[part.id] = part;
      part.mats = [];
      part.obj.traverse((o) => { if (o.isMesh) { o.material = o.material.clone(); part.mats.push({ m: o.material, op: o.material.opacity, tr: o.material.transparent, em: o.material.emissive.clone(), ei: o.material.emissiveIntensity }); } });
      const box = new THREE.Box3().setFromObject(part.obj);
      const el = document.createElement('div'); el.className = 'm3-label'; el.textContent = part.label;
      const lab = new CSS2DObject(el);
      const c = box.getCenter(new THREE.Vector3()), top = box.max.y;
      lab.position.set(c.x - part.obj.position.x, top - part.obj.position.y + 0.15, c.z - part.obj.position.z);
      part.obj.add(lab); part.label3 = lab; part.labelEl = el;
    }
    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.enableDamping = true; this.controls.autoRotate = true; this.controls.autoRotateSpeed = 0.7;
    this.fit();
    this.e = 0; this.eTarget = 0; this.focus = null; this.manual = null;
    this.t0 = performance.now();
    const loop = () => {
      const t = (performance.now() - this.t0) / 1000;
      this.e += ((this.manual ?? this.eTarget) - this.e) * 0.06;
      for (const part of this.model.parts) part.obj.position.copy(part.base).addScaledVector(part.dir, this.e);
      this.model.update(t, this.e, this.P);
      this.frameFor(this.e);
      this.showLabels();
      this.controls.update();
      this.renderer.render(this.scene, this.camera);
      this.labels.render(this.scene, this.camera);
      this.raf = requestAnimationFrame(loop);
    };
    this.raf = requestAnimationFrame(loop);
  }

  fit() {
    const frame = (explode) => {
      const box = new THREE.Box3();
      for (const part of this.model.parts) { part.obj.position.copy(part.base).addScaledVector(part.dir, explode); box.expandByObject(part.obj); }
      for (const part of this.model.parts) part.obj.position.copy(part.base);
      const sphere = box.getBoundingSphere(new THREE.Sphere());
      return { c: sphere.center, d: sphere.radius / Math.sin((this.camera.fov * Math.PI) / 360) * 0.78 };
    };
    this.f0 = frame(0); this.f1 = frame(1);
    const dir = (this.model.cam || V(3.2, 2.2, 5)).clone().normalize();
    this.camera.position.copy(this.f0.c).addScaledVector(dir, this.f0.d);
    this.controls.target.copy(this.f0.c);
    this.camera.near = this.f1.d / 100; this.camera.far = this.f1.d * 10; this.camera.updateProjectionMatrix();
    this.userZoomed = false;
    this.controls.addEventListener('start', () => { this.userZoomed = true; });
  }

  frameFor(e) {
    if (this.userZoomed) return;
    const c = this.f0.c.clone().lerp(this.f1.c, e), d = this.f0.d + (this.f1.d - this.f0.d) * e;
    const off = this.camera.position.clone().sub(this.controls.target);
    this.controls.target.lerp(c, 0.08);
    off.setLength(off.length() + (d - off.length()) * 0.08);
    this.camera.position.copy(this.controls.target).add(off);
  }

  setFocus(id) {
    this.focus = id;
    for (const part of this.model.parts) {
      const on = !id || part.id === id;
      for (const r of part.mats) {
        r.m.transparent = r.tr || !on; r.m.opacity = on ? r.op : Math.min(r.op, 0.26); r.m.depthWrite = on && !r.tr;
        r.m.emissive.copy(id && part.id === id ? new THREE.Color(0x5EE6A8) : r.em);
        r.m.emissiveIntensity = id && part.id === id ? Math.max(0.35, r.ei) : r.ei;
        r.m.needsUpdate = true;
      }
      part.labelEl.className = 'm3-label' + (id && part.id === id ? ' focus' : id ? ' faint' : '');
    }
    const part = id && this.P[id];
    if (part) { this.side.style.display = ''; this.side.innerHTML = '<b></b><p></p>'; this.side.querySelector('b').textContent = part.label; this.side.querySelector('p').textContent = part.detail; }
    else this.side.style.display = 'none';
  }

  showLabels() {
    const all = !this.focus && this.e > 0.5;
    for (const part of this.model.parts) part.labelEl.style.opacity = (all || part.id === this.focus) ? 1 : 0;
  }

  step(i, st) {
    this.setFocus(st.focus || null);
    if (st.explode != null) { this.eTarget = st.explode; this.manual = null; }
  }

  key(k) {
    if (k === 'e' || k === 'E') this.manual = (this.manual ?? this.eTarget) > 0.5 ? 0 : 1;
  }
  keys() { return '<b>E</b> take apart &nbsp; <b>drag</b> rotate &nbsp; <b>scroll</b> zoom'; }

  resize() {
    const W = this.stage.clientWidth, H = this.stage.clientHeight;
    this.renderer.setSize(W, H); this.labels.setSize(W, H);
    this.camera.aspect = W / H; this.camera.updateProjectionMatrix();
  }

  destroy() { cancelAnimationFrame(this.raf); this.controls.dispose(); this.renderer.dispose(); }
}

export function modelSteps(id) { return (MODELS[id] || MODELS.engine).steps; }
export function modelTitle(id) { return (MODELS[id] || MODELS.engine).title; }
