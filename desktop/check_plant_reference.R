args <- commandArgs(trailingOnly = TRUE)
if (length(args) != 1L || !nzchar(args[[1L]])) {
  stop("用法: Rscript check_plant_reference.R <输出目录>", call. = FALSE)
}

output_dir <- args[[1L]]
if (file.exists(output_dir) && !dir.exists(output_dir)) {
  stop("输出路径不是目录: ", output_dir, call. = FALSE)
}
if (!dir.exists(output_dir) &&
    !dir.create(output_dir, recursive = TRUE, showWarnings = FALSE)) {
  stop("无法创建输出目录: ", output_dir, call. = FALSE)
}
output_dir <- normalizePath(output_dir, winslash = "/", mustWork = TRUE)

file_names <- c("raw.csv", "estimates.csv", "pairs.csv", "anova.csv")
output_paths <- file.path(output_dir, file_names)
existing <- file.exists(output_paths)
if (any(existing)) {
  stop(
    "拒绝覆盖已有文件: ",
    paste(output_paths[existing], collapse = ", "),
    call. = FALSE
  )
}

plant_growth <- datasets::PlantGrowth
raw <- data.frame(
  group = as.character(plant_growth$group),
  weight = plant_growth$weight,
  stringsAsFactors = FALSE
)

groups <- levels(plant_growth$group)
estimates <- do.call(
  rbind,
  lapply(groups, function(group_name) {
    values <- raw$weight[raw$group == group_name]
    interval <- stats::t.test(
      values,
      alternative = "two.sided",
      conf.level = 0.95
    )$conf.int
    data.frame(
      group = group_name,
      n = length(values),
      mean = mean(values),
      sd = stats::sd(values),
      lower = unname(interval[[1L]]),
      upper = unname(interval[[2L]]),
      stringsAsFactors = FALSE
    )
  })
)
rownames(estimates) <- NULL

pair_indices <- utils::combn(seq_along(groups), 2L, simplify = FALSE)
pairs <- do.call(
  rbind,
  lapply(pair_indices, function(indices) {
    a <- groups[[indices[[1L]]]]
    b <- groups[[indices[[2L]]]]
    values_a <- raw$weight[raw$group == a]
    values_b <- raw$weight[raw$group == b]
    test <- stats::t.test(
      values_a,
      values_b,
      alternative = "two.sided",
      var.equal = FALSE
    )
    data.frame(
      a = a,
      b = b,
      difference = mean(values_a) - mean(values_b),
      p = test$p.value,
      stringsAsFactors = FALSE
    )
  })
)
rownames(pairs) <- NULL
pairs$p_holm <- stats::p.adjust(pairs$p, method = "holm")

anova_table <- summary(stats::aov(weight ~ group, data = raw))[[1L]]
anova_result <- data.frame(
  F = unname(anova_table[["F value"]][[1L]]),
  df1 = unname(anova_table[["Df"]][[1L]]),
  df2 = unname(anova_table[["Df"]][[2L]]),
  p = unname(anova_table[["Pr(>F)"]][[1L]])
)

oneway_check <- stats::oneway.test(
  weight ~ group,
  data = raw,
  var.equal = TRUE
)
ci_half_width <- stats::qt(0.975, estimates$n - 1) *
  estimates$sd / sqrt(estimates$n)
stopifnot(
  nrow(raw) == nrow(plant_growth),
  identical(raw$group, as.character(plant_growth$group)),
  identical(raw$weight, plant_growth$weight),
  nrow(estimates) == length(groups),
  nrow(pairs) == choose(length(groups), 2L),
  isTRUE(all.equal(
    estimates$mean - estimates$lower,
    ci_half_width,
    tolerance = 1e-12
  )),
  all(pairs$p >= 0 & pairs$p <= 1),
  all(pairs$p_holm >= pairs$p & pairs$p_holm <= 1),
  isTRUE(all.equal(
    pairs$p_holm,
    stats::p.adjust(pairs$p, method = "holm"),
    tolerance = 0
  )),
  isTRUE(all.equal(
    anova_result$F,
    unname(oneway_check$statistic),
    tolerance = 1e-12
  )),
  isTRUE(all.equal(
    c(anova_result$df1, anova_result$df2),
    unname(oneway_check$parameter),
    tolerance = 0
  )),
  isTRUE(all.equal(
    anova_result$p,
    oneway_check$p.value,
    tolerance = 1e-12
  ))
)

write_utf8_csv <- function(data, path) {
  connection <- file(path, open = "wt", encoding = "UTF-8")
  on.exit(close(connection), add = TRUE)
  utils::write.csv(
    data,
    file = connection,
    row.names = FALSE,
    quote = FALSE,
    na = "NA"
  )
}

write_utf8_csv(raw, output_paths[[1L]])
write_utf8_csv(estimates, output_paths[[2L]])
write_utf8_csv(pairs, output_paths[[3L]])
write_utf8_csv(anova_result, output_paths[[4L]])
