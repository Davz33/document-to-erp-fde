//! Batch AP match. Same decision table as the Python loop.
//!
//! Line format, tab-separated integers:
//! vendor_found po_found po_open currency_ok vendor_po_ok remaining inv_qty po_total inv_total duplicate dup_window
//!
//! Host rustc build of the Rattle dialect match program.

use std::fs::File;
use std::io::{self, BufRead, Write};

const POSTED: usize = 0;
const UNKNOWN_VENDOR: usize = 1;
const MISSING_PO: usize = 2;
const PO_CLOSED: usize = 3;
const VENDOR_MISMATCH: usize = 4;
const CURRENCY_MISMATCH: usize = 5;
const QTY_OVER: usize = 6;
const TOTAL_MISMATCH: usize = 7;
const DUPLICATE: usize = 8;
const DUPLICATE_WINDOW: usize = 9;
const AMOUNT_BAND: usize = 10;
const DATE_BAND: usize = 11;
const PAYMENT_HOLD: usize = 12;
const POSTED_VARIANCE: usize = 13;
const PAYMENT_TERMS: usize = 14;
const N_OUTCOMES: usize = 15;

const NAMES: [&str; N_OUTCOMES] = [
    "posted",
    "unknown_vendor",
    "missing_po",
    "po_closed",
    "vendor_mismatch",
    "currency_mismatch",
    "qty_over_remaining",
    "total_mismatch",
    "duplicate_invoice",
    "duplicate_window",
    "amount_out_of_tolerance",
    "date_out_of_tolerance",
    "payment_hold",
    "posted_variance",
    "payment_terms_invalid",
];

fn decide(
    vendor_found: u64,
    po_found: u64,
    po_open: u64,
    currency_ok: u64,
    vendor_po_ok: u64,
    remaining: u64,
    inv_qty: u64,
    po_total: u64,
    inv_total: u64,
    duplicate: u64,
    dup_window: u64,
    amount_delta: u64,
    date_delta: u64,
    amount_tol: u64,
    date_tol: u64,
    hold_above: u64,
    hold_set: bool,
    due_slip: u64,
) -> usize {
    let mut amount_delta = amount_delta;
    if amount_delta == 0 && po_total != inv_total {
        amount_delta = if po_total > inv_total {
            po_total - inv_total
        } else {
            inv_total - po_total
        };
    }
    if vendor_found == 0 {
        return UNKNOWN_VENDOR;
    }
    if po_found == 0 {
        return MISSING_PO;
    }
    if duplicate != 0 {
        return DUPLICATE;
    }
    if dup_window != 0 {
        return DUPLICATE_WINDOW;
    }
    if po_open == 0 {
        return PO_CLOSED;
    }
    if vendor_po_ok == 0 {
        return VENDOR_MISMATCH;
    }
    if currency_ok == 0 {
        return CURRENCY_MISMATCH;
    }
    if due_slip > 0 {
        return PAYMENT_TERMS;
    }
    if inv_qty > remaining {
        return QTY_OVER;
    }
    if amount_delta > amount_tol {
        return if amount_tol == 0 { TOTAL_MISMATCH } else { AMOUNT_BAND };
    }
    if date_delta > date_tol {
        return DATE_BAND;
    }
    let ceiling = if hold_set { hold_above } else { amount_tol };
    if amount_delta > ceiling {
        return PAYMENT_HOLD;
    }
    if amount_delta > 0 {
        return POSTED_VARIANCE;
    }
    POSTED
}

fn replay_flag(line: &str) -> bool {
    line.split('\t')
        .nth(19)
        .map(|part| parse_u64(part) > 0)
        .unwrap_or(false)
}

fn parse_u64(s: &str) -> u64 {
    let mut n: u64 = 0;
    for b in s.bytes() {
        if b >= b'0' && b <= b'9' {
            n = n.saturating_mul(10).saturating_add((b - b'0') as u64);
        }
    }
    n
}

fn classify_line(line: &str) -> Option<(usize, u64, u64, u64, u64)> {
    let mut fields = [0u64; 21];
    let mut i = 0usize;
    for part in line.split('\t') {
        if i >= 21 {
            break;
        }
        fields[i] = parse_u64(part);
        i += 1;
    }
    if i < 10 {
        return None;
    }
    let code = decide(
        fields[0], fields[1], fields[2], fields[3], fields[4], fields[5], fields[6], fields[7],
        fields[8], fields[9], fields[10], fields[11], fields[12], fields[13], fields[14],
        fields[15], i > 15,
        if i > 20 { fields[20] } else { 0 },
    );
    let vendor = if i > 16 { fields[16] } else { 0 };
    let elapsed = if i > 17 { fields[17] } else { 0 };
    let invoice = fields[8];
    let booked = if i > 18 { fields[18] } else { invoice };
    Some((code, vendor, elapsed, invoice, booked))
}

fn run_batch_json() -> i32 {
    let stdin = io::stdin();
    let mut counts = [0u64; N_OUTCOMES];
    let mut rows = 0u64;
    let mut slowest_vendor = 0u64;
    let mut slowest_us = 0u64;
    let mut seen_time = false;
    let mut extracted_cents = 0u64;
    let mut posted_cents = 0u64;
    let mut held_cents = 0u64;
    let mut exception_cents = 0u64;
    for line in stdin.lock().lines() {
        let Ok(line) = line else {
            continue;
        };
        if line.is_empty() {
            continue;
        }
        if let Some((code, vendor, elapsed, invoice, booked)) = classify_line(&line) {
            counts[code] += 1;
            rows += 1;
            if !seen_time || elapsed > slowest_us {
                slowest_us = elapsed;
                slowest_vendor = vendor;
                seen_time = true;
            }
            extracted_cents += invoice;
            if code == POSTED || code == POSTED_VARIANCE {
                posted_cents += booked;
            } else if code == PAYMENT_HOLD {
                held_cents += booked;
            } else {
                exception_cents += booked;
            }
        }
    }
    let posted_count = counts[POSTED] + counts[POSTED_VARIANCE];
    let held_count = counts[PAYMENT_HOLD];
    let duplicate_count = counts[DUPLICATE] + counts[DUPLICATE_WINDOW];
    let exception_count = rows - posted_count - held_count - duplicate_count;
    let mut out = io::stdout();
    writeln!(out, "{{").unwrap();
    writeln!(out, "  \"rows\": {rows},").unwrap();
    for i in 0..N_OUTCOMES {
        writeln!(out, "  \"{}\": {},", NAMES[i], counts[i]).unwrap();
    }
    writeln!(out, "  \"posted_count\": {posted_count},").unwrap();
    writeln!(out, "  \"held_count\": {held_count},").unwrap();
    writeln!(out, "  \"duplicate_count\": {duplicate_count},").unwrap();
    writeln!(out, "  \"exception_count\": {exception_count},").unwrap();
    writeln!(out, "  \"slowest_vendor_code\": {slowest_vendor},").unwrap();
    writeln!(out, "  \"slowest_us\": {slowest_us},").unwrap();
    writeln!(out, "  \"reconcile_extracted\": {extracted_cents},").unwrap();
    writeln!(out, "  \"reconcile_posted\": {posted_cents},").unwrap();
    writeln!(out, "  \"reconcile_held\": {held_cents},").unwrap();
    writeln!(out, "  \"reconcile_exception\": {exception_cents}").unwrap();
    writeln!(out, "}}").unwrap();
    if extracted_cents != posted_cents + held_cents + exception_cents {
        return 2;
    }
    0
}

fn print_codes_json() {
    let mut out = io::stdout();
    write!(out, "{{").unwrap();
    for i in 0..N_OUTCOMES {
        if i > 0 {
            write!(out, ",").unwrap();
        }
        write!(out, "\"{}\":{i}", NAMES[i]).unwrap();
    }
    writeln!(out, "}}").unwrap();
}

fn run_outcome_filter(name: &str) -> i32 {
    let mut wanted: Option<usize> = None;
    for i in 0..N_OUTCOMES {
        if name == NAMES[i] {
            wanted = Some(i);
            break;
        }
    }
    let Some(wanted) = wanted else {
        let mut err = io::stderr();
        let _ = writeln!(err, "unknown outcome: {name}");
        let mut known = String::new();
        for i in 0..N_OUTCOMES {
            known.push(' ');
            known.push_str(NAMES[i]);
        }
        let _ = writeln!(err, "known:{known}");
        return 64;
    };
    let stdin = io::stdin();
    let mut out = io::stdout();
    for line in stdin.lock().lines() {
        let Ok(line) = line else {
            continue;
        };
        if line.is_empty() {
            continue;
        }
        if let Some((code, _vendor, _elapsed, _invoice, _booked)) = classify_line(&line) {
            if code == wanted {
                let _ = writeln!(out, "{line}");
            }
        }
    }
    0
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    if args.len() > 1 && args[1] == "--codes" {
        print_codes_json();
        return;
    }
    if args.len() > 1 && args[1] == "--json" {
        std::process::exit(run_batch_json());
    }
    let mut i = 1usize;
    while i < args.len() {
        if args[i] == "--outcome" {
            if i + 1 >= args.len() {
                let _ = writeln!(io::stderr(), "--outcome needs an outcome name");
                std::process::exit(64);
            }
            std::process::exit(run_outcome_filter(&args[i + 1]));
        }
        i += 1;
    }
    let mut audit_path: Option<String> = None;
    let mut i = 1usize;
    while i < args.len() {
        if args[i] == "--audit-file" && i + 1 < args.len() {
            audit_path = Some(args[i + 1].clone());
            i += 2;
            continue;
        }
        i += 1;
    }
    let mut audit_file = audit_path.and_then(|path| File::create(path).ok());
    let stdin = io::stdin();
    let mut counts = [0u64; N_OUTCOMES];
    let mut rows = 0u64;
    let mut slowest_vendor = 0u64;
    let mut slowest_us = 0u64;
    let mut seen_time = false;
    let mut extracted_cents = 0u64;
    let mut posted_cents = 0u64;
    let mut held_cents = 0u64;
    let mut exception_cents = 0u64;
    let mut row_index = 0u64;
    for line in stdin.lock().lines() {
        let Ok(line) = line else {
            continue;
        };
        if line.is_empty() {
            continue;
        }
        if let Some((code, vendor, elapsed, invoice, booked)) = classify_line(&line) {
            counts[code] += 1;
            rows += 1;
            row_index += 1;
            if let Some(file) = audit_file.as_mut() {
                let replay = replay_flag(&line);
                if replay {
                    let _ = writeln!(
                        file,
                        "{{\"kind\":\"batch_row\",\"row\":{row_index},\"code\":{code},\"outcome\":\"{}\",\"vendor_code\":{vendor},\"latency_us\":{elapsed},\"invoice_cents\":{invoice},\"idempotent\":true}}",
                        NAMES[code]
                    );
                } else {
                    let _ = writeln!(
                        file,
                        "{{\"kind\":\"batch_row\",\"row\":{row_index},\"code\":{code},\"outcome\":\"{}\",\"vendor_code\":{vendor},\"latency_us\":{elapsed},\"invoice_cents\":{invoice}}}",
                        NAMES[code]
                    );
                }
            }
            if !seen_time || elapsed > slowest_us {
                slowest_us = elapsed;
                slowest_vendor = vendor;
                seen_time = true;
            }
            extracted_cents += invoice;
            if code == POSTED || code == POSTED_VARIANCE {
                posted_cents += booked;
            } else if code == PAYMENT_HOLD {
                held_cents += booked;
            } else {
                exception_cents += booked;
            }
        }
    }
    let posted_count = counts[POSTED] + counts[POSTED_VARIANCE];
    let held_count = counts[PAYMENT_HOLD];
    let duplicate_count = counts[DUPLICATE] + counts[DUPLICATE_WINDOW];
    let exception_count = rows - posted_count - held_count - duplicate_count;
    let mut out = io::stdout();
    let _ = writeln!(out, "rows\t{rows}");
    for i in 0..N_OUTCOMES {
        let _ = writeln!(out, "{}\t{}", NAMES[i], counts[i]);
    }
    let _ = writeln!(out, "posted_count\t{posted_count}");
    let _ = writeln!(out, "held_count\t{held_count}");
    let _ = writeln!(out, "duplicate_count\t{duplicate_count}");
    let _ = writeln!(out, "exception_count\t{exception_count}");
    let _ = writeln!(out, "slowest_vendor_code\t{slowest_vendor}");
    let _ = writeln!(out, "slowest_us\t{slowest_us}");
    let _ = writeln!(out, "reconcile_extracted\t{extracted_cents}");
    let _ = writeln!(out, "reconcile_posted\t{posted_cents}");
    let _ = writeln!(out, "reconcile_held\t{held_cents}");
    let _ = writeln!(out, "reconcile_exception\t{exception_cents}");
    if extracted_cents != posted_cents + held_cents + exception_cents {
        std::process::exit(2);
    }
}
