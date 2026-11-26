# Example task texts

These files show the task text (`TASK.md`) of each kind of session, as written by `zesta/prompts.py`.
The folder paths are placeholders. In the later session of the all-spots mode, the regions are those of the first session;
the three regions shown here are an example.

| File | Session |
|---|---|
| `expression_zero_shot.md` | zero-shot expression prediction, first session (480 spots, 50 genes, HEST-Bench task IDC) |
| `expression_all_spots_later_session.md` | all-spots mode: assigning the regions of the first session to further spots |
| `regions_given_categories.md` | region recognition with given categories (scheme `her2_breast`) |
| `regions_tiles_only.md` | the same without the overview and the spot positions |
| `tile_benchmark.md` | independent tiles of a tile benchmark (scheme `crc_9class`) |
| `retrieval.md` | retrieval from a reference slide (48 test spots) |

Every session is started with the same one-line prompt:

```
Read the file <session folder>/TASK.md and follow its instructions exactly. It says which files you may read and which single file, if any, you may write.
```
