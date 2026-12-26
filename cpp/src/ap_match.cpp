/* Batch AP match. Same decision table as document_to_erp.bench.engine
 * and rattle/ap_match/src/main.rt.
 *
 * Line format, tab-separated integers:
 * vendor_found po_found po_open currency_ok vendor_po_ok
 * remaining inv_qty po_total inv_total duplicate dup_window
 *
 * stdin: one row per line. stdout: rows and named counts.
 */

#include <cstdint>
#include <fstream>
#include <iostream>
#include <sstream>
#include <string>

namespace {

enum Outcome {
    POSTED = 0,
    UNKNOWN_VENDOR = 1,
    MISSING_PO = 2,
    PO_CLOSED = 3,
    VENDOR_MISMATCH = 4,
    CURRENCY_MISMATCH = 5,
    QTY_OVER = 6,
    TOTAL_MISMATCH = 7,
    DUPLICATE = 8,
    DUPLICATE_WINDOW = 9,
    AMOUNT_BAND = 10,
    DATE_BAND = 11,
    PAYMENT_HOLD = 12,
    POSTED_VARIANCE = 13,
    PAYMENT_TERMS = 14,
    N_OUTCOMES = 15
};

const char *NAMES[N_OUTCOMES] = {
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
};

int decide(
    std::int64_t vendor_found,
    std::int64_t po_found,
    std::int64_t po_open,
    std::int64_t currency_ok,
    std::int64_t vendor_po_ok,
    std::int64_t remaining,
    std::int64_t inv_qty,
    std::int64_t po_total,
    std::int64_t inv_total,
    std::int64_t duplicate,
    std::int64_t dup_window,
    std::int64_t amount_delta,
    std::int64_t date_delta,
    std::int64_t amount_tol,
    std::int64_t date_tol,
    std::int64_t hold_above,
    std::int64_t due_slip)
{
    if (amount_delta == 0 && po_total != inv_total) {
        amount_delta = po_total > inv_total ? po_total - inv_total : inv_total - po_total;
    }
    if (vendor_found == 0) {
        return UNKNOWN_VENDOR;
    }
    if (po_found == 0) {
        return MISSING_PO;
    }
    if (duplicate != 0) {
        return DUPLICATE;
    }
    if (dup_window != 0) {
        return DUPLICATE_WINDOW;
    }
    if (po_open == 0) {
        return PO_CLOSED;
    }
    if (vendor_po_ok == 0) {
        return VENDOR_MISMATCH;
    }
    if (currency_ok == 0) {
        return CURRENCY_MISMATCH;
    }
    if (due_slip > 0) {
        return PAYMENT_TERMS;
    }
    if (inv_qty > remaining) {
        return QTY_OVER;
    }
    if (amount_delta > amount_tol) {
        return amount_tol == 0 ? TOTAL_MISMATCH : AMOUNT_BAND;
    }
    if (date_delta > date_tol) {
        return DATE_BAND;
    }
    if (hold_above < 0) {
        hold_above = amount_tol;
    }
    if (amount_delta > hold_above) {
        return PAYMENT_HOLD;
    }
    if (amount_delta > 0) {
        return POSTED_VARIANCE;
    }
    return POSTED;
}

bool is_space(char ch)
{
    return ch == ' ' || ch == '\t' || ch == '\r' || ch == '\n';
}

bool parse_i64(const char *begin, const char *end, std::int64_t *out)
{
    while (begin < end && (*begin == ' ' || *begin == '\t')) {
        ++begin;
    }
    while (end > begin && (end[-1] == ' ' || end[-1] == '\t' || end[-1] == '\r')) {
        --end;
    }
    if (begin == end) {
        return false;
    }
    bool neg = false;
    if (*begin == '-') {
        neg = true;
        ++begin;
        if (begin == end) {
            return false;
        }
    }
    std::int64_t n = 0;
    for (const char *p = begin; p < end; ++p) {
        if (*p < '0' || *p > '9') {
            return false;
        }
        n = n * 10 + (*p - '0');
    }
    *out = neg ? -n : n;
    return true;
}

bool classify_line(
    const std::string &raw,
    int *code,
    std::int64_t *vendor,
    std::int64_t *elapsed,
    std::int64_t *invoice,
    std::int64_t *booked)
{
    std::size_t start = 0;
    while (start < raw.size() && is_space(raw[start])) {
        ++start;
    }
    std::size_t stop = raw.size();
    while (stop > start && is_space(raw[stop - 1])) {
        --stop;
    }
    if (start == stop) {
        return false;
    }

    std::int64_t nums[21] = {0};
    int nfields = 0;
    std::size_t field_start = start;
    for (std::size_t i = start; i <= stop; ++i) {
        if (i != stop && raw[i] != '\t') {
            continue;
        }
        if (nfields < 21) {
            if (!parse_i64(raw.data() + field_start, raw.data() + i, &nums[nfields])) {
                return false;
            }
        }
        ++nfields;
        field_start = i + 1;
    }
    if (nfields < 10) {
        return false;
    }
    *code = decide(
        nums[0], nums[1], nums[2], nums[3], nums[4], nums[5], nums[6], nums[7], nums[8],
        nums[9],
        nfields > 10 ? nums[10] : 0,
        nfields > 11 ? nums[11] : 0,
        nfields > 12 ? nums[12] : 0,
        nfields > 13 ? nums[13] : 0,
        nfields > 14 ? nums[14] : 0,
        nfields > 15 ? nums[15] : -1,
        nfields > 20 ? nums[20] : 0);
    *vendor = nfields > 16 ? nums[16] : 0;
    *elapsed = nfields > 17 ? nums[17] : 0;
    *invoice = nums[8];
    *booked = nfields > 18 ? nums[18] : nums[8];
    return true;
}

}  // namespace

int run_batch_json()
{
    std::uint64_t counts[N_OUTCOMES] = {0};
    std::uint64_t rows = 0;
    std::int64_t slowest_vendor = 0;
    std::int64_t slowest_us = -1;
    std::int64_t extracted_cents = 0;
    std::int64_t posted_cents = 0;
    std::int64_t held_cents = 0;
    std::int64_t exception_cents = 0;
    std::string line;
    while (std::getline(std::cin, line)) {
        if (line.empty()) {
            continue;
        }
        int code = 0;
        std::int64_t vendor = 0;
        std::int64_t elapsed = 0;
        std::int64_t invoice = 0;
        std::int64_t booked = 0;
        if (!classify_line(line, &code, &vendor, &elapsed, &invoice, &booked)) {
            continue;
        }
        counts[code] += 1;
        rows += 1;
        extracted_cents += invoice;
        if (code == POSTED || code == POSTED_VARIANCE) {
            posted_cents += booked;
        } else if (code == PAYMENT_HOLD) {
            held_cents += booked;
        } else {
            exception_cents += booked;
        }
        if (elapsed > slowest_us) {
            slowest_us = elapsed;
            slowest_vendor = vendor;
        }
    }
    if (slowest_us < 0) {
        slowest_us = 0;
    }
    std::uint64_t posted_count = counts[POSTED] + counts[POSTED_VARIANCE];
    std::uint64_t held_count = counts[PAYMENT_HOLD];
    std::uint64_t duplicate_count = counts[DUPLICATE] + counts[DUPLICATE_WINDOW];
    std::uint64_t exception_count = rows - posted_count - held_count - duplicate_count;
    std::cout << "{\n  \"rows\": " << rows << ",\n";
    for (int i = 0; i < N_OUTCOMES; ++i) {
        std::cout << "  \"" << NAMES[i] << "\": " << counts[i] << ",\n";
    }
    std::cout << "  \"posted_count\": " << posted_count << ",\n";
    std::cout << "  \"held_count\": " << held_count << ",\n";
    std::cout << "  \"duplicate_count\": " << duplicate_count << ",\n";
    std::cout << "  \"exception_count\": " << exception_count << ",\n";
    std::cout << "  \"slowest_vendor_code\": " << slowest_vendor << ",\n";
    std::cout << "  \"slowest_us\": " << slowest_us << ",\n";
    std::cout << "  \"reconcile_extracted\": " << extracted_cents << ",\n";
    std::cout << "  \"reconcile_posted\": " << posted_cents << ",\n";
    std::cout << "  \"reconcile_held\": " << held_cents << ",\n";
    std::cout << "  \"reconcile_exception\": " << exception_cents << "\n}\n";
    if (extracted_cents != posted_cents + held_cents + exception_cents) {
        return 2;
    }
    return 0;
}

void print_codes_json()
{
    std::cout << '{';
    for (int i = 0; i < N_OUTCOMES; ++i) {
        if (i) {
            std::cout << ',';
        }
        std::cout << '"' << NAMES[i] << "\":" << i;
    }
    std::cout << "}\n";
}

int run_outcome_filter(const std::string &name)
{
    int wanted = -1;
    for (int i = 0; i < N_OUTCOMES; ++i) {
        if (name == NAMES[i]) {
            wanted = i;
            break;
        }
    }
    if (wanted < 0) {
        std::cerr << "unknown outcome: " << name << '\n';
        std::cerr << "known:";
        for (int i = 0; i < N_OUTCOMES; ++i) {
            std::cerr << ' ' << NAMES[i];
        }
        std::cerr << '\n';
        return 64;
    }
    std::string line;
    while (std::getline(std::cin, line)) {
        if (line.empty()) {
            continue;
        }
        int code = 0;
        std::int64_t vendor = 0;
        std::int64_t elapsed = 0;
        std::int64_t invoice = 0;
        std::int64_t booked = 0;
        if (!classify_line(line, &code, &vendor, &elapsed, &invoice, &booked)) {
            continue;
        }
        if (code == wanted) {
            std::cout << line << '\n';
        }
    }
    return 0;
}

int main(int argc, char **argv)
{
    if (argc > 1 && std::string(argv[1]) == "--codes") {
        print_codes_json();
        return 0;
    }
    for (int i = 1; i < argc; ++i) {
        if (std::string(argv[i]) == "--outcome") {
            if (i + 1 >= argc) {
                std::cerr << "--outcome needs an outcome name\n";
                return 64;
            }
            return run_outcome_filter(argv[i + 1]);
        }
    }
    if (argc > 1 && std::string(argv[1]) == "--json") {
        return run_batch_json();
    }
    const char *audit_path = nullptr;
    for (int i = 1; i < argc; ++i) {
        if (std::string(argv[i]) == "--audit-file" && i + 1 < argc) {
            audit_path = argv[++i];
        }
    }
    std::ofstream audit;
    if (audit_path != nullptr) {
        audit.open(audit_path, std::ios::trunc);
    }
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);

    std::uint64_t counts[N_OUTCOMES] = {0};
    std::uint64_t rows = 0;
    std::int64_t slowest_vendor = 0;
    std::int64_t slowest_us = -1;
    std::int64_t extracted_cents = 0;
    std::int64_t posted_cents = 0;
    std::int64_t held_cents = 0;
    std::int64_t exception_cents = 0;
    std::string line;
    std::uint64_t row_index = 0;
    while (std::getline(std::cin, line)) {
        if (line.empty()) {
            continue;
        }
        int code = 0;
        std::int64_t vendor = 0;
        std::int64_t elapsed = 0;
        std::int64_t invoice = 0;
        std::int64_t booked = 0;
        if (!classify_line(line, &code, &vendor, &elapsed, &invoice, &booked)) {
            continue;
        }
        counts[code] += 1;
        rows += 1;
        row_index += 1;
        if (audit.is_open()) {
            std::int64_t replay = 0;
            {
                std::size_t start = 0;
                std::size_t stop = line.size();
                int field = 0;
                std::size_t field_start = 0;
                for (std::size_t i = 0; i <= stop; ++i) {
                    if (i != stop && line[i] != '\t') {
                        continue;
                    }
                    if (field == 19) {
                        parse_i64(line.data() + field_start, line.data() + i, &replay);
                        break;
                    }
                    ++field;
                    field_start = i + 1;
                }
            }
            audit << "{\"kind\":\"batch_row\",\"row\":" << row_index << ",\"code\":" << code
                  << ",\"outcome\":\"" << NAMES[code] << "\",\"vendor_code\":" << vendor
                  << ",\"latency_us\":" << elapsed << ",\"invoice_cents\":" << invoice;
            if (replay != 0) {
                audit << ",\"idempotent\":true";
            }
            audit << "}\n";
        }
        extracted_cents += invoice;
        if (code == POSTED || code == POSTED_VARIANCE) {
            posted_cents += booked;
        } else if (code == PAYMENT_HOLD) {
            held_cents += booked;
        } else {
            exception_cents += booked;
        }
        if (elapsed > slowest_us) {
            slowest_us = elapsed;
            slowest_vendor = vendor;
        }
    }
    if (slowest_us < 0) {
        slowest_us = 0;
    }

    std::cout << "rows\t" << rows << '\n';
    for (int i = 0; i < N_OUTCOMES; ++i) {
        std::cout << NAMES[i] << '\t' << counts[i] << '\n';
    }
    std::cout << "posted_count\t" << (counts[POSTED] + counts[POSTED_VARIANCE]) << '\n';
    std::cout << "held_count\t" << counts[PAYMENT_HOLD] << '\n';
    std::cout << "duplicate_count\t" << (counts[DUPLICATE] + counts[DUPLICATE_WINDOW]) << '\n';
    std::uint64_t exception_count = rows
        - (counts[POSTED] + counts[POSTED_VARIANCE])
        - counts[PAYMENT_HOLD]
        - (counts[DUPLICATE] + counts[DUPLICATE_WINDOW]);
    std::cout << "exception_count\t" << exception_count << '\n';
    std::cout << "slowest_vendor_code\t" << slowest_vendor << '\n';
    std::cout << "slowest_us\t" << slowest_us << '\n';
    std::cout << "reconcile_extracted\t" << extracted_cents << '\n';
    std::cout << "reconcile_posted\t" << posted_cents << '\n';
    std::cout << "reconcile_held\t" << held_cents << '\n';
    std::cout << "reconcile_exception\t" << exception_cents << '\n';
    if (extracted_cents != posted_cents + held_cents + exception_cents) {
        return 2;
    }
    return 0;
}
