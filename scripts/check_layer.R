args <- commandArgs(TRUE)
for (item in args[-1]) {
  pair <- strsplit(item, "=", fixed = TRUE)[[1]]
  pkg <- pair[1]
  stopifnot(requireNamespace(pkg, quietly = TRUE),
            identical(normalizePath(dirname(find.package(pkg))), normalizePath(args[1])),
            packageDescription(pkg)$Version == pair[2])
  cat(item, "\n")
}
