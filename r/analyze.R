# AP inbox summary from the clerk CSV.
# Usage: Rscript r/analyze.R .demo-output/exceptions.csv

args <- commandArgs(trailingOnly = TRUE)
path <- if (length(args) >= 1) args[[1]] else ".demo-output/exceptions.csv"
if (!file.exists(path)) {
  stop(paste("missing", path, "- run the Python demo with --export-exceptions first"))
}

rows <- read.csv(path, stringsAsFactors = FALSE)
cat("rows:", nrow(rows), "\n")
if ("reason" %in% names(rows)) {
  print(tapply(rows$invoice_id, rows$reason, length))
}
if ("vendor" %in% names(rows)) {
  print(tapply(rows$invoice_id, rows$vendor, length))
}
if ("amount_gap" %in% names(rows)) {
  gap <- as.numeric(rows$amount_gap)
  cat("amount gap mean:", round(mean(gap, na.rm = TRUE), 2), "\n")
  cat("amount gap max:", round(max(gap, na.rm = TRUE), 2), "\n")
}
