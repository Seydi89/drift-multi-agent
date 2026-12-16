"""Execute all pure-Python notebook cells without Jupyter socket transport."""
import base64
import contextlib
import io
import os
from pathlib import Path
import nbformat
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import IPython.display

base=Path(__file__).resolve().parent
os.chdir(base)
path=base/'dowker_zigzag_pilot.ipynb'
nb=nbformat.read(path,as_version=4)
namespace={'__name__':'__main__'}
outputs=[]

def display(*objects,**kwargs):
    for obj in objects:
        data={'text/plain':repr(obj)}
        if hasattr(obj,'_repr_html_'):
            html=obj._repr_html_()
            if html:data['text/html']=html
        outputs.append(nbformat.v4.new_output('display_data',data=data,metadata={}))

def show(*args,**kwargs):
    for number in plt.get_fignums():
        fig=plt.figure(number);buffer=io.BytesIO();fig.savefig(buffer,format='png',dpi=130,bbox_inches='tight')
        outputs.append(nbformat.v4.new_output('display_data',data={'image/png':base64.b64encode(buffer.getvalue()).decode()},metadata={}))
    plt.close('all')

IPython.display.display=display
plt.show=show
index=0
for cell in nb.cells:
    if cell.cell_type!='code':continue
    index+=1;outputs=[];stdout=io.StringIO();stderr=io.StringIO()
    with contextlib.redirect_stdout(stdout),contextlib.redirect_stderr(stderr):
        exec(compile(cell.source,f'notebook-cell-{index}','exec'),namespace)
    if stdout.getvalue():outputs.append(nbformat.v4.new_output('stream',name='stdout',text=stdout.getvalue()))
    if stderr.getvalue():outputs.append(nbformat.v4.new_output('stream',name='stderr',text=stderr.getvalue()))
    cell.execution_count=index;cell.outputs=outputs
nb.metadata['validation_execution']='All cells executed sequentially with Python/headless Matplotlib; Jupyter kernel transport was unavailable in execution environment.'
nbformat.validate(nb)
nbformat.write(nb,path)
print(f'Executed {index} code cells; assertions and tests passed.')
