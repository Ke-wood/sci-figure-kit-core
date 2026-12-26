args <- commandArgs(trailingOnly=TRUE)
x <- switch(args[1],
    khroma = c("khroma/bright", khroma::colour("bright")(6)),
    ggpubfigs = c("ggpubfigs/wong_eight", ggpubfigs::friendly_pal("wong_eight",8)),
    paletteer = c("paletteer/Set2", as.character(paletteer::paletteer_d("RColorBrewer::Set2",8))),
    deutan = colorspace::deutan(args[-1]),
    stop("Unknown palette"))
cat(paste(sub("^([#][0-9a-fA-F]{6})[fF]{2}$","\\1",x),collapse=" "))
