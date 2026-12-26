import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from visual_qc import place_labels,merge,grayscale

assert grayscale(["#000000","#ffffff"]) == ["#000000","#ffffff"]
a,b = ["#ff0000","#ffffff"],["#FFFFFF","#FF0000"]
rows = merge([("a","cat",a),("b","cat",b),("c","cat",a),("d","other",a)])
assert len(rows)==3 and rows[0]["sources"]==["a","c"]
fig,ax=plt.subplots(figsize=(4,3),dpi=100)
labels=[ax.text(.42+i*.004,.48+i*.002,f"Item {i}") for i in range(8)]
seed=np.random.get_state()
result=place_labels(ax,labels,2)
assert result["before"]==28 and result["after"]==0, result
assert np.array_equal(seed[1],np.random.get_state()[1])
print(result)
