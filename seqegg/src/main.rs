//! seqegg: equality saturation over sequential AIGs with explicit-init registers.
//!
//! Input  (JSON, from scripts/stage2.py): inputs, latches {init, next}, outputs, ands.
//! Output (JSON): the saturated (possibly cyclic) e-graph, the output roots and
//! run statistics. Extraction is done separately (scripts/extract.py).
//!
//! Semantics: every e-class denotes a Boolean *stream* starting at the reset
//! cycle. `r0 x` / `r1 x` is a register with initial value 0 / 1:
//! (rb x)(0) = b, (rb x)(t+1) = x(t). Every rewrite below is a stream identity
//! under this semantics, so all unions are sound from the initial state.
//! Placeholders `ph_k` stand for latch outputs while building the cyclic graph
//! and are never extracted.
//!
//! Certificate mode (7th argument = path): explanations are enabled and the
//! complete merge history is written as JSON: the table of every e-node ever
//! created (`table`, children are table ids), every rule-justified union
//! (`unions`: [lhs id, rhs id, rule name]; latch definitions use the reason
//! `latch:k`), and the final class of every table id (`class`, used only by the
//! certificate emitter, never by the checker). Congruence unions are not
//! listed: the checker recomputes congruence closure itself.

use egg::*;
use serde::{Deserialize, Serialize};
use std::collections::HashMap;
use std::time::{Duration, Instant};

define_language! {
    #[derive(Serialize, Deserialize)]
    pub enum SeqLang {
        "and" = And([Id; 2]),
        "not" = Not(Id),
        "r0" = R0(Id),
        "r1" = R1(Id),
        Sym(Symbol),
    }
}

#[derive(Deserialize)]
struct InLatch {
    init: u8,
    next: u32,
}

#[derive(Deserialize)]
struct InAig {
    inputs: Vec<String>,
    latches: Vec<InLatch>,
    outputs: Vec<u32>,
    ands: Vec<[u32; 3]>,
    /// signal pairs proved equal from reset by induction (scripts/induct.py)
    #[serde(default)]
    merges: Vec<[u32; 2]>,
}

#[derive(Serialize)]
struct OutNode {
    op: String,
    children: Vec<usize>,
    orig: bool,
}

#[derive(Serialize)]
struct OutClass {
    id: usize,
    nodes: Vec<OutNode>,
}

#[derive(Serialize)]
struct OutGraph {
    classes: Vec<OutClass>,
    roots: Vec<usize>,
    stats: HashMap<String, String>,
}

fn rules(set: &str) -> Vec<Rewrite<SeqLang, ()>> {
    let mut v: Vec<Rewrite<SeqLang, ()>> = vec![
        rewrite!("comm"; "(and ?a ?b)" => "(and ?b ?a)"),
        rewrite!("assoc-l"; "(and ?a (and ?b ?c))" => "(and (and ?a ?b) ?c)"),
        rewrite!("assoc-r"; "(and (and ?a ?b) ?c)" => "(and ?a (and ?b ?c))"),
        rewrite!("dneg"; "(not (not ?a))" => "?a"),
        rewrite!("idem"; "(and ?a ?a)" => "?a"),
        rewrite!("contra"; "(and ?a (not ?a))" => "c0"),
        rewrite!("zero"; "(and ?a c0)" => "c0"),
        rewrite!("one"; "(and ?a (not c0))" => "?a"),
        // a & (a | b') = a
        rewrite!("absorb"; "(and ?a (not (and (not ?a) ?b)))" => "?a"),
        // a & !(a & b) = a & !b
        rewrite!("absorb-neg"; "(and ?a (not (and ?a ?b)))" => "(and ?a (not ?b))"),
        // a&b | a&c = a & (b | c)   (factoring, both directions)
        rewrite!("factor"; "(not (and (not (and ?a ?b)) (not (and ?a ?c))))"
                 => "(and ?a (not (and (not ?b) (not ?c))))"),
        rewrite!("distrib"; "(and ?a (not (and (not ?b) (not ?c))))"
                 => "(not (and (not (and ?a ?b)) (not (and ?a ?c))))"),
    ];
    if set.contains("retime") && !set.contains("agnostic") {
        // Forward retiming across AND/NOT with exact init propagation, and the
        // corresponding backward moves (init choices that are always valid).
        v.extend(vec![
            rewrite!("fwd-00"; "(and (r0 ?a) (r0 ?b))" => "(r0 (and ?a ?b))"),
            rewrite!("fwd-01"; "(and (r0 ?a) (r1 ?b))" => "(r0 (and ?a ?b))"),
            rewrite!("fwd-11"; "(and (r1 ?a) (r1 ?b))" => "(r1 (and ?a ?b))"),
            rewrite!("bwd-0"; "(r0 (and ?a ?b))" => "(and (r0 ?a) (r0 ?b))"),
            rewrite!("bwd-1"; "(r1 (and ?a ?b))" => "(and (r1 ?a) (r1 ?b))"),
            rewrite!("not-r0"; "(not (r0 ?a))" => "(r1 (not ?a))"),
            rewrite!("not-r1"; "(not (r1 ?a))" => "(r0 (not ?a))"),
            rewrite!("r1-not"; "(r1 (not ?a))" => "(not (r0 ?a))"),
            rewrite!("r0-not"; "(r0 (not ?a))" => "(not (r1 ?a))"),
            rewrite!("r0-c0"; "(r0 c0)" => "c0"),
            rewrite!("r1-c1"; "(r1 (not c0))" => "(not c0)"),
        ]);
    }
    if set.contains("agnostic") {
        // ABLATION ONLY: retiming rules that ignore initial values (every
        // retimed register gets init 0). Sound only when all inits are 0
        // *and* only 00-moves fire; used to show why init-awareness matters.
        v.extend(vec![
            rewrite!("ag-fwd-00"; "(and (r0 ?a) (r0 ?b))" => "(r0 (and ?a ?b))"),
            rewrite!("ag-fwd-01"; "(and (r0 ?a) (r1 ?b))" => "(r0 (and ?a ?b))"),
            rewrite!("ag-fwd-11"; "(and (r1 ?a) (r1 ?b))" => "(r0 (and ?a ?b))"),
            rewrite!("ag-bwd-0"; "(r0 (and ?a ?b))" => "(and (r0 ?a) (r0 ?b))"),
            rewrite!("ag-bwd-1"; "(r1 (and ?a ?b))" => "(and (r0 ?a) (r0 ?b))"),
            rewrite!("ag-not-r0"; "(not (r0 ?a))" => "(r0 (not ?a))"),
            rewrite!("ag-not-r1"; "(not (r1 ?a))" => "(r0 (not ?a))"),
        ]);
    }
    v
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    if args.len() < 4 {
        eprintln!("usage: seqegg <in.json> <out.json> <ruleset> [node_limit] [iter_limit] [time_limit_s]");
        std::process::exit(2);
    }
    let node_limit: usize = args.get(4).map(|s| s.parse().unwrap()).unwrap_or(20000);
    let iter_limit: usize = args.get(5).map(|s| s.parse().unwrap()).unwrap_or(12);
    let time_limit: u64 = args.get(6).map(|s| s.parse().unwrap()).unwrap_or(30);
    let cert_path: Option<&String> = args.get(7);
    let inp: InAig = serde_json::from_str(&std::fs::read_to_string(&args[1]).unwrap()).unwrap();

    let mut eg: EGraph<SeqLang, ()> = EGraph::default();
    if cert_path.is_some() {
        eg = eg.with_explanations_enabled().without_explanation_length_optimization();
    }
    let c0 = eg.add(SeqLang::Sym("c0".into()));
    let ni = inp.inputs.len();
    let nl = inp.latches.len();
    // var -> class (var 0 is constant false)
    let mut var: Vec<Id> = vec![c0];
    for name in &inp.inputs {
        var.push(eg.add(SeqLang::Sym(format!("pi:{}", name).into())));
    }
    for k in 0..nl {
        var.push(eg.add(SeqLang::Sym(format!("ph:{}", k).into())));
    }
    let lit = |eg: &mut EGraph<SeqLang, ()>, var: &Vec<Id>, l: u32| -> Id {
        let c = var[(l >> 1) as usize];
        if l & 1 == 1 { eg.add(SeqLang::Not(c)) } else { c }
    };
    for a in &inp.ands {
        let x = lit(&mut eg, &var, a[1]);
        let y = lit(&mut eg, &var, a[2]);
        let id = eg.add(SeqLang::And([x, y]));
        assert_eq!(var.len() as u32, a[0] >> 1);
        var.push(id);
    }
    for (k, l) in inp.latches.iter().enumerate() {
        let n = lit(&mut eg, &var, l.next);
        let r = if l.init == 1 { eg.add(SeqLang::R1(n)) } else { eg.add(SeqLang::R0(n)) };
        eg.union_trusted(r, var[1 + ni + k], format!("latch:{}", k));
    }
    let roots: Vec<Id> = inp.outputs.iter().map(|&o| lit(&mut eg, &var, o)).collect();
    // inductive merges: each pair was proved equal from reset (base + step)
    for (k, m) in inp.merges.iter().enumerate() {
        let a = lit(&mut eg, &var, m[0]);
        let b = lit(&mut eg, &var, m[1]);
        eg.union_trusted(a, b, format!("ind:{}", k));
    }
    eg.rebuild();
    // remember the original e-nodes (gives the extractor a feasible hint)
    let mut orig: std::collections::HashSet<(Id, SeqLang)> = Default::default();
    for c in eg.classes() {
        for n in &c.nodes {
            orig.insert((eg.find(c.id), n.clone()));
        }
    }
    let n0 = eg.total_number_of_nodes();

    let t0 = Instant::now();
    let mut runner = Runner::default();
    if cert_path.is_some() {
        runner = runner.with_explanations_enabled();
    }
    let runner = runner
        .with_egraph(eg)
        .with_node_limit(node_limit)
        .with_iter_limit(iter_limit)
        .with_time_limit(Duration::from_secs(time_limit))
        .run(&rules(&args[3]));
    let sat_time = t0.elapsed().as_secs_f64();
    let mut eg = runner.egraph;
    if cert_path.is_some() {
        eg.rebuild();
    }

    let orig_canon: std::collections::HashSet<(Id, SeqLang)> = orig
        .iter()
        .map(|(cid, on)| (eg.find(*cid), on.clone().map_children(|x| eg.find(x))))
        .collect();
    let mut index: HashMap<Id, usize> = HashMap::new();
    for (k, c) in eg.classes().enumerate() {
        index.insert(c.id, k);
    }
    let mut classes = Vec::new();
    for c in eg.classes() {
        let mut nodes = Vec::new();
        for n in &c.nodes {
            let (op, ch): (String, Vec<Id>) = match n {
                SeqLang::And([a, b]) => ("and".into(), vec![*a, *b]),
                SeqLang::Not(a) => ("not".into(), vec![*a]),
                SeqLang::R0(a) => ("r0".into(), vec![*a]),
                SeqLang::R1(a) => ("r1".into(), vec![*a]),
                SeqLang::Sym(s) => (s.to_string(), vec![]),
            };
            let children = ch.iter().map(|x| index[&eg.find(*x)]).collect();
            // an original node may have been canonicalised; compare canonically
            let canon = n.clone().map_children(|x| eg.find(x));
            let is_orig = orig_canon.contains(&(c.id, canon));
            nodes.push(OutNode { op, children, orig: is_orig });
        }
        classes.push(OutClass { id: index[&c.id], nodes });
    }
    let mut stats = HashMap::new();
    stats.insert("ruleset".into(), args[3].clone());
    stats.insert("nodes_before".into(), n0.to_string());
    stats.insert("nodes_after".into(), eg.total_number_of_nodes().to_string());
    stats.insert("classes_after".into(), eg.number_of_classes().to_string());
    stats.insert("iterations".into(), runner.iterations.len().to_string());
    stats.insert("stop_reason".into(), format!("{:?}", runner.stop_reason));
    stats.insert("saturation_time".into(), format!("{:.3}", sat_time));
    let out = OutGraph {
        classes,
        roots: roots.iter().map(|r| index[&eg.find(*r)]).collect(),
        stats,
    };
    std::fs::write(&args[2], serde_json::to_string(&out).unwrap()).unwrap();
    if let Some(p) = cert_path {
        let tc = Instant::now();
        write_history(&eg, &index, p);
        eprintln!("history written in {:.3}s", tc.elapsed().as_secs_f64());
    }
}

/// Dump the explanation table and rule unions (see module docs).
fn write_history(eg: &EGraph<SeqLang, ()>, index: &HashMap<Id, usize>, path: &str) {
    use ciborium::value::Value;
    // the explanation table is crate-private in egg 0.9.5; read it through serde
    let mut buf = Vec::new();
    ciborium::ser::into_writer(eg, &mut buf).unwrap();
    let v: Value = ciborium::de::from_reader(&buf[..]).unwrap();
    let field = |m: &Value, k: &str| -> Value {
        m.as_map().unwrap().iter().find(|(a, _)| a.as_text() == Some(k)).unwrap().1.clone()
    };
    let explain = field(&v, "explain");
    let rows = field(&explain, "explainfind");
    let mut table: Vec<(String, Vec<u64>)> = Vec::new();
    for row in rows.as_array().unwrap() {
        let node = field(row, "node");
        let (tag, arg) = &node.as_map().unwrap()[0];
        let op = match tag.as_text().unwrap() {
            "And" => "and".to_string(),
            "Not" => "not".to_string(),
            "R0" => "r0".to_string(),
            "R1" => "r1".to_string(),
            "Sym" => arg.as_text().unwrap().to_string(),
            t => panic!("unknown node {}", t),
        };
        let int = |x: &Value| -> u64 { u64::try_from(x.as_integer().unwrap()).unwrap() };
        let children: Vec<u64> = match tag.as_text().unwrap() {
            "Sym" => vec![],
            "And" => arg.as_array().unwrap().iter().map(int).collect(),
            _ => vec![int(arg)],
        };
        table.push((op, children));
    }
    let unions: Vec<(usize, usize, String)> = eg
        .get_union_equalities()
        .into_iter()
        .map(|(a, b, r)| (usize::from(a), usize::from(b), r.to_string()))
        .collect();
    let class: Vec<usize> = (0..table.len()).map(|t| index[&eg.find(Id::from(t))]).collect();
    let out = serde_json::json!({"table": table, "unions": unions, "class": class});
    std::fs::write(path, serde_json::to_string(&out).unwrap()).unwrap();
}
