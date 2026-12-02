# Varbank 2.0 guide

Knowledge source for the varbank_docs_search tool. Each "## " section is one searchable chunk and ends with its source:
"Varbank Help" = Varbank's own help texts; "observed in Varbank data" = seen in the guest data set; "general genetics knowledge" = standard
background, not a Varbank statement.

## What Varbank 2.0 is
Varbank is the exome and genome analysis pipeline and database of the Cologne Center for Genomics (CCG). Varbank 2.0 uses the GRCh38 genome build and Ensembl build 90; the older Varbank uses GRCh37. Modules: read alignment (BWA-MEM, GATK), SNV and short INDEL calling (Mpileup, HaplotypeCaller, Platypus), de novo detection in trios or pairs (DeNovoGear), runs of homozygosity (ALLEGRO linkage analysis), CNV detection from coverage (XHMM, CoNIFER, ExomeDepth), and the CCG's own COMBINE and FUNC modules for merging calls and functional annotation. Protein changes are written in 3-letter code. Annotation includes gnomAD, ClinVar and a low complexity region filter.
Source: Varbank Help

## Workflow: from datasets to the variant table
On the Datasets/Filtering tab the user selects samples in the "Select Data Sets" table and sets the filters below it. "Show variations" applies the filters on the Varbank server; only variants that pass appear in the Variation Data table on the Variants tab, with one column per selected sample. "Show kinship" calculates relationships between the selected samples. "Restore default settings" resets all filters. The selected samples are also used on the Alignments, Gene Coverage and CNV details pages.
Source: Varbank Help

## Datasets table: sample identity columns (AB, Prid, Sid, Aid, Sample, Pedigree, Project, Owner)
- AB: group selector (A or B). Filters can be set separately for the two groups to define genetic models, e.g. the patient in A and the parents in B. Editable; SIDs can also be pasted into the "Select SIDs Group A/B" fields.
- Prid: project ID. Sid: sample ID. Aid: alignment ID (the processed sequencing data of a sample).
- Sample: sample name. Pedigree: family name (editable); members of one family share it.
- Project: project short name. Owner: sample owner.
In the guest data, sample names end in P, M or V within a family (e.g. AHC-1P, AHC-1M, AHC-1V); the DeNovo column shows P is the child, so M and V are most likely mother (Mutter) and father (Vater).
Source: Varbank Help; suffix meaning observed in Varbank data

## Datasets table: Phenotype, SubPhenTypes and Comment columns
Phenotype is the phenotype of the person, SubPhenTypes adds further phenotype details, and Comment holds any information. All three are free text typed by users (editable), not HPO codes. Varbank suggests using them as labels or tags to group and find datasets. In the guest data only the affected children have a Phenotype, e.g. "Alternating hemiplegia of childhood".
Source: Varbank Help; example observed in Varbank data

## Datasets table: Gender and DeNovo columns
- Gender: predicted from the fraction of reads on chrY versus chrX (YX ratio), not entered by a user. Males roughly 0.0135-0.045, females below 0.0035.
- DeNovo: shows whether the sample was part of a trio or paired-sample analysis ("-" otherwise), e.g. TRIO_CHILD:FSID3259:MSID3260 means the sample is the child and its father and mother have sample IDs 3259 and 3260. Parents show TRIO_FATHER or TRIO_MOTHER.
Source: Varbank Help; example values observed in Varbank data

## Datasets table: sequencing columns (EnrichmentKit, EnrichType, Pipeline, GenBuild, EnsBuild, Timestamp, Runs, ReadLen, RunType)
- EnrichmentKit / EnrichType: target enrichment kit and type, e.g. an exome kit and EXOME (only the protein-coding parts of genes are sequenced).
- Pipeline: analysis pipeline version. GenBuild: genome build used for the alignment (GRCh38). EnsBuild: Ensembl build used for annotation.
- Timestamp: time of upload into the database.
- Runs: sequencing run ID(s); several if runs were merged. ReadLen: read length in bases. RunType: PE = paired end, SE = single end, MP = multiplex.
Source: Varbank Help

## Datasets table: coverage columns (Cov 1x to Cov 100x, Mean Cov)
Cov 1x, 2x, 10x, 20x, 30x, 40x, 50x and 100x give the percent of target regions covered at least that many times; Mean Cov is the mean coverage. Higher is better: low coverage means variants in poorly covered regions may be missed, so an empty sample cell is weaker evidence. As a rough guide for exomes, Cov 20x above about 90% and a mean coverage above about 50 are considered good.
Source: Varbank Help (definitions); general genetics knowledge (thresholds)

## Datasets table: read and library columns (TotalReads, UniqueReads, UniqueMappedReads, PercUR, PercUMR, Freemix, LibSize, LibSizeDev)
- TotalReads, UniqueReads, UniqueMappedReads: number of all, unique and unique mapped reads. PercUR / PercUMR: percent of unique and of unique mapped reads among all reads.
- Freemix: estimated fraction of contamination with another person's DNA, from the VerifyBamID tool. Low is good.
- LibSize: library (fragment) size in base pairs measured from aligned reads; LibSizeDev: its standard deviation.
Source: Varbank Help

## Datasets table: homozygosity and ratio columns (ROH_SUM, PercRHS, HetHomRatio, TiTvRatio)
- ROH_SUM: total length of autosomal runs of homozygosity in megabases. PercRHS: percent of rare homozygous SNVs among all rare SNVs (autosomes only).
- Large ROH_SUM values suggest the parents may be related (consanguinity), which makes a recessive homozygous cause more likely.
- HetHomRatio (heterozygous/homozygous variants) and TiTvRatio (transition/transversion ratio) are data quality checks; an exome TiTv near 2.8 is typical of good data.
Source: Varbank Help (ROH_SUM, PercRHS); general genetics knowledge (interpretation, HetHomRatio, TiTvRatio)

## Filters: groups A/B and the Genetic model selector
Filters can be set separately for group A and group B. The "Genetic model" selector fills in recommended default values for a genetic model; the user can then change single settings. Varbank's help refers to a best practice filtering document for details. Models seen in the selector: default, dominant, recessive consanguine, recessive comp-het without parents, recessive comp-het with parents, and de novo (trios/pairs).
Source: Varbank Help; model list observed in Varbank

## Filters: what each genetic model preset sets
Observed preset values (they may change between Varbank versions):
- default: group A allele read frequency 25-100% (heterozygous or homozygous).
- dominant: group A 25-75%, i.e. heterozygous only.
- recessive consanguine: group A 75-100% (homozygous) and "ROH spans variation" on.
- recessive comp-het without/with parents: heterozygous calls (25-75%); two heterozygous variants in the same gene are looked for, with or without the parents' data.
- de novo (trios/pairs): the de novo probability filter (PPDNM) on.
Common defaults: consequences LOF, MISSENSE and SPLICE; gnomAD frequency at most 1%; InhouseDB frequency at most 5%.
Source: observed in Varbank

## Filter: allele read frequency
The share of reads carrying the variant allele compared with reads carrying the reference allele, in percent. Typical ranges: 25-75 for heterozygous calls and 75-100 for homozygous calls. It can be set separately for groups A and B.
Source: Varbank Help

## Filter: gene burden fraction
The fraction of samples in a group that must have a variant in the same gene. Use it when the same gene is expected to be affected in several samples. With cases and controls in different groups and different fractions, an increased burden of rare variants can be checked. Counting per gene is always done (BrdA/BrdB columns); filtering by fraction needs the check box.
Source: Varbank Help

## Filter: ROH spans variation
ROH means runs of homozygosity, a marker of shared haplotypes in consanguineous families or of large deletions. With this filter only variants inside a ROH remain. Homozygous disease variants in affected members of consanguineous families are very likely inside a ROH.
Source: Varbank Help

## Filter: de novo probability (PPDNM)
The posterior probability that a call is de novo, i.e. not following Mendelian inheritance from the parents (PPDNM, from DeNovoGear trio or pair analysis). Higher thresholds give more specific filtering. A de novo call should still be confirmed, e.g. by Sanger sequencing of the trio.
Source: Varbank Help; confirmation advice is general genetics knowledge

## Filter: population frequency in gnomAD (Max pop allele freq, Max count hom gnomAD)
- Max pop allele freq (%) gnomAD: the maximal allowed allele frequency; Varbank uses the gnomAD sub-population with the highest frequency. Default about 1%.
- Max count hom gnomAD: the maximal allowed number of homozygous carriers in gnomAD; useful in recessive models.
A variant that is common in the general population is unlikely to cause a rare disease.
Source: Varbank Help; last sentence general genetics knowledge

## Filter: InhouseDB frequency
Filters variants by how often they occur in the CCG's in-house data sets. The main goal is to remove common pipeline-specific artifacts. Varbank uses predefined sets of unrelated samples per enrichment kit and read length and picks the best fitting one.
- Max freq (%) seen SNVs+short INDELs: maximal allowed frequency of samples with the call.
- Alternatively "max inhouse allele frequency" uses the highest frequency among all kits, for kits missing from the InhouseDB.
- Max freq (%) seen CNVs, with an intersection limit (25, 50 or 75%) that decides when two CNVs count as the same; the overlap must hold in both directions.
Source: Varbank Help

## Filter: low complexity regions (LCR_IH3)
Removes variants overlapping low complexity regions published by Heng Li (2014). Variant calls in such repetitive sequence are often unreliable.
Source: Varbank Help

## Filters: variation type, regions, genes, gene panels and keywords
- Variation type: SNV (single nucleotide variation), INDEL (insertion, deletion or both), CNV (copy number variation), ROH (run of homozygosity).
- Regions: chromosomes and coordinates, e.g. 1,chr2;3:4000000,MT:1-1000.
- Genes: list of genes in HGNC or Ensembl format; large structural variants spanning a gene are also found. A gene list can be saved as a panel and reloaded later.
- Keywords: genes that the "Full search" of the Explore genes page would return for these keywords.
Source: Varbank Help

## Filters: consequences, target distance, HGMD/ClinVar only, transcript type
- Consequences: categories of functional effect, e.g. LOF (loss of function), MISSENSE, SPLICE.
- Max target dist: maximal distance to the next enrichment target; exomes and gene panels are pre-filtered to target +200 bp.
- HGMD/ClinVar only: keeps only variants with an entry in HGMD (professional) or ClinVar.
- Transcript type: filters transcript biotype groups, e.g. protein coding.
Source: Varbank Help

## Filters: quality control for SNVs and short INDELs
- Sensitivity: high sensitivity loses fewer true variants but gives more false positives.
- Quorum level SNV / INDEL: how many variant callers must agree; otherwise the call is filtered out.
- Exclude Mpileup-only INDELs: many INDELs called only by Mpileup are wrong.
- Count strict: when set, variants filtered out for any reason are not counted in GrA/GrB/BrdA/BrdB.
Source: Varbank Help

## Filters: GATK quality values (FILTER, VQSLOD, QD, FS, ReadPosRankSum, MQ, MQRankSum)
- FILTER: GATK filter column after variant quality score recalibration (VQSR); PASS and the quality tranches reflect VQSLOD windows.
- VQSLOD: log odds of being a true versus a false variant.
- QD: variant quality normalized by depth.
- FS: Phred-scaled Fisher's exact test p-value for strand bias (high = biased).
- ReadPosRankSum: Z-score for a read position bias of alternative versus reference reads.
- MQ: RMS mapping quality. MQRankSum: Z-score comparing mapping qualities of alternative and reference reads.
Source: Varbank Help

## Filters: quality control for CNVs and ROHs
- Sensitivity classes and "Quorum level CNV" (how many CNV callers must agree).
- ROH overlaps CNV-deletion: large deletions should be found by both methods.
- Show ExomeDepth calls: whether to show CNVs called only by ExomeDepth.
- DEL-ZRD / DUP-ZRD: mean normalized read depth (Z-score) over the interval, negative for deletions, positive for duplications. DEL-ZRPKM / DUP-ZRPKM: the same from CoNIFER's SVD Z-score of RPKM. DEL-RT / DUP-RT: observed/expected read depth ratio (<1 deletion, >1 duplication).
- QSOME: Phred-scaled quality of some CNV event in the interval. BF: ExomeDepth Bayes factor (log10 likelihood ratio of deletion versus normal copy number). LOD: log odds for a ROH (max 1.2).
Source: Varbank Help

## Pathogenicity prediction scores (dbNSFP rank scores and median filter)
Scores come from dbNSFP/dbSCSNV v3.4. Filtering uses normalized rank scores from 0 (benign) to 1 (pathogenic): a rank score of 0.9 means the variant is more likely damaging than 90% of all possible SNVs scored by that method, which makes different tools comparable. Variants can be filtered by the median rank score of the selected tools. Most dbNSFP scores exist only for coding regions and SNVs. Predictions are not evidence of pathogenicity and say nothing about phenotype fit.
Source: Varbank Help; last sentence general genetics knowledge

## Pathogenicity prediction tools and their letters
In the Prediction string each letter is one tool: A SIFT, B PolyPhen2 HDIV, C PolyPhen2 HVAR (preferred for Mendelian disease), D LRT, E MutationTaster, F MutationAssessor, G FATHMM, H PROVEAN, I VEST3, J MetaSVM, K MetaLR, L M-CAP, M REVEL, N MutPred 1.2, O CADD, P DANN, Q FATHMM-MKL, R Eigen-PC, S GenoCanyon, T-W fitCons (integrated, GM12878, H1-hESC, HUVEC); conservation scores 1 GERP++ RS, 2 phyloP100way vertebrate, 3 phyloP20way mammalian, 4 phastCons100way vertebrate, 5 phastCons20way mammalian, 6 SiPhy 29way; splicing scores a ADA score, b RF score (dbscSNV). About 30 tools in total.
Source: Varbank Help

## Splicing filters (MaxEnt, PWM, score change, cryptic sites, branch points)
Varbank scores splice sites with the Maximum Entropy model (Yeo and Burge) for U2-type introns and with position weight matrices (PWM) for U2/U12 core splice sites and branch points, choosing the most probable intron type. Filtering uses the score change in percent: (mutant score - wild type score) / |wild type score| x 100; a change of -15 means the wild type score dropped by 15%. The change is appended to the SPLICE consequence. "Min wt score" removes sites with very low wild type scores (possible wrong gene models). Cryptic splice sites (score change >10% and minimum score 1) and U2 branch points give many false positives and are off by default.
Source: Varbank Help

## Translation start filters (TIS, START_GAIN, START_SCORECHANGE, NO_START)
Varbank scores the strength of translation initiation sites (TIS, Kozak motif). A changed wild type TIS is reported as START_SCORECHANGE with the score change in percent, a destroyed start codon as NO_START, and a new TIS created in the 5'UTR as START_GAIN_[score change]. Positive and negative score change filters remove variants whose TIS change is above or below the set value.
Source: Varbank Help

## Variants tab: how the Variation Data table works
Each row is the effect of one variant on one transcript, so one variant can appear in several rows (e.g. ATP1A3 p.Val322Asp, p.Val333Asp and p.Val335Asp are one variant on three transcripts); count variants by position, not rows. Columns can be sorted by clicking the header and filtered in real time with the field under each header; more filtering via "Find record". Export (Excel, or VCF for single samples) includes only selected rows, and "select all" only affects the current page; a larger page size is needed for more rows. Double-clicking a row opens the Alignments page (SNVs, short INDELs), ROH details (ROH) or CNV details (CNV). Clicking an HGNC symbol opens gene and disease information from Entrez, the Mouse Genome Database and Orphanet.
Source: Varbank Help; transcript example observed in Varbank data

## Variants tab: Phenomizer (HPO terms box, Phen-P, Phenomizer Description)
Varbank can query the Phenomizer tool to rank variants by the patient's phenotype: paste HPO IDs (Human Phenotype Ontology, e.g. HP:0001250) into the "HPO terms" field and press "Run Phenomizer". Phen-P is the Phenomizer p-value (smaller means a better match with the given HPO terms) and "Phenomizer Description" lists diseases of the gene matching the terms. The table is sorted by Phen-P. This ranks but does not remove variants.
Source: Varbank Help

## Variant columns: position (Chr, Start, End, Size, Ref, Alt, Type)
- Chr: chromosome (linked to the UCSC genome browser). Start / End: variant start and end on GRCh38.
- Size: variant length; not set for insertions without allele information.
- Ref / Alt: reference and alternative allele.
- Type: SNV, INDEL (short deletion, insertion or both), ROH or CNV.
Source: Varbank Help

## Variant columns: gene and transcript (HGNC, EnsGene, EnsRNA, EnsProt, Strand, Biotype, CCDS, RefSeq)
- HGNC: official gene symbol (HUGO Gene Nomenclature Committee), e.g. ATP1A3.
- EnsGene, EnsRNA, EnsProt: Ensembl gene, transcript and translation IDs.
- Strand: gene orientation (1 or -1). Biotype: transcript biotype in Ensembl notation, e.g. protein_coding.
- CCDS: consensus coding sequence ID. RefSeq: NCBI RefSeq ID (NM_...).
Source: Varbank Help

## Variant columns: MutPos, Dist5SS and Dist3SS
- MutPos: position relative to the transcript, e.g. CDS.1 = coding sequence of exon 1, INT.5 = intron 5, 5UTR.1 / 3UTR.9 = 5' or 3' untranslated region of that exon, UTR.2 = exon 2 of a non-coding transcript, UST = upstream/promoter, CDS.2_3UTR.3 = spanning from exon 2 coding sequence to the 3'UTR of exon 3.
- Dist5SS / Dist3SS: distance to the next 5' or 3' splice site; negative numbers are exonic, positive numbers intronic positions.
Source: Varbank Help

## Variant columns: ConseqClass
ConseqClass is one of LOF, MISSENSE, SPLICE, SAME_SENSE, INTRAGENIC_REGULATORY, INTRAGENIC, EXTRAGENIC_REGULATORY, EXTRAGENIC. Varbank's LOF class is broader than the strict loss-of-function definition: it also contains changes such as START_GAIN. For a strict LoF set (stop gain, frameshift, canonical splice) use the Consequence column. A row can carry several classes, e.g. MISSENSE,SPLICE.
Source: Varbank Help (class list); observed in Varbank data (LOF contents)

## Variant columns: Consequence types (coding changes)
- STOP_GAIN: a new stop codon. FRAMESHIFT: a short insertion/deletion shifts the reading frame. NO_START / NO_STOP: start or stop codon lost. NO_POLYA: 3'UTR poly-A signal lost.
- MISSENSE: SNVs or in-frame INDELs that change the protein sequence but not its length. DELETION / INSERTION / INDEL: in-frame changes of protein length. SAME_SENSE: synonymous, protein unchanged.
- START_GAIN: a new Kozak motif in the 5'UTR. START_SCORECHANGE: wild type Kozak motif score changed.
- PROMOTER: in the promoter region. SPAN_CDS: spans coding sequence. GENE_AFFECTED / GENES_AFFECTED: an imprecise variant (e.g. CNV) covers one or several genes. INTRAGENIC / EXTRAGENIC: no functional annotation inside or outside a gene.
Source: Varbank Help

## Variant columns: Consequence types (splicing)
- SPLICE_5_U2_MES, SPLICE_3_U2_MES: scored with the U2 maximum entropy model at the 5' or 3' splice site. SPLICE_5_U2_PWM, SPLICE_3_U2_PWM, SPLICE_5_U12_PWM, SPLICE_3_U12_PWM: scored with position weight matrices. SPLICE_BP_U2_PWM, SPLICE_BP_U12_PWM: branch point models.
- CRYPTIC_5SS_ACTIVATION / CRYPTIC_3SS_ACTIVATION: a cryptic splice site is activated.
- EXON_SKIP / INTRON_SKIP: an exon or an intron is skipped. EXON_INTRON_BOUNDARY: the variant spans the boundary. SPLICE_SITE_SMALL_INTRON: splice site of a very small intron.
The percent score change is appended to the consequence.
Source: Varbank Help

## Variant columns: MutCDNA and MutProt (HGVS notation)
MutCDNA is the cDNA annotation (e.g. c.3452C>T) and MutProt the protein annotation in 3-letter code (e.g. p.Pro1151Leu = proline 1151 changed to leucine). Several values in one cell or several rows mean several transcripts of the same variant.
Source: Varbank Help; examples observed in Varbank data

## Variant columns: frequency (VarFreq, InhouseFreq, Ih_freq, Ih_wt/het/hom)
- VarFreq: maximal observed frequency of the variant in any gnomAD sub-population (0-1), i.e. the general population, not Varbank's own data. Empty usually means the variant is not in gnomAD.
- InhouseFreq (Ih_freq): frequency observed in the CCG InhouseDB.
- Ih_wt/het/hom: numbers of in-house samples that are wild type, heterozygous or homozygous, e.g. 15104,256,4. A variant frequent in-house but rare in gnomAD may be a lab-specific artifact; many healthy homozygous carriers argue against a severe recessive cause.
Source: Varbank Help (VarFreq, InhouseFreq); observed in Varbank data (Ih_wt/het/hom); interpretation general genetics knowledge

## Variant columns: VarInfo (dbSNP, HGMD and ClinVar IDs)
VarInfo gives the variant's names in dbSNP, HGMD and ClinVar, e.g. DBSNP=rs139294803, CLINVAR=128304. An ID shows only that a record exists; it does not give the classification. Use the clinvar_lookup tool for the current ClinVar classification. In the guest AHC data VarInfo is often empty.
Source: Varbank Help; example observed in Varbank data

## Variant columns: OMIM and Orphanet (gene-disease links)
- OMIM: diseases linked to the gene with MIM numbers, sometimes with the inheritance mode in brackets, e.g. "[MIM:615120]Myasthenic syndrome, congenital, 8 [recessive?]" or "[dominant?]". Useful to check zygosity against the gene's inheritance mode.
- Orphanet: rare diseases linked to the gene in Orphanet.
These describe the gene, not the specific variant.
Source: observed in Varbank data

## Variant columns: pLI (gene constraint)
pLI (0-1, from gnomAD) is the probability that the gene is intolerant to loss of one copy. Values of 0.9 or more mean loss-of-function variants in this gene are more likely harmful, even heterozygous (dominant). For missense variants pLI says little.
Source: observed in Varbank data (column); general genetics knowledge (meaning)

## Variant columns: MedPred, Prediction and CADD Phred
- MedPred dbNSFP: median of the dbNSFP rank scores of the prediction tools (0 benign to 1 damaging).
- Prediction dbNSFP: colored one-letter string, one letter per tool, red = pathogenic to blue = benign; clicking shows details.
- CADD Phred: CADD score on the Phred scale; 20 or more is among the 1% most damaging possible variants, 30 or more among the top 0.1%.
- MedPred / Prediction dbMTS: similar scores for microRNA binding sites.
All are predictions, not evidence.
Source: Varbank Help (MedPred, Prediction); observed in Varbank data and general genetics knowledge (CADD Phred, dbMTS)

## Variant columns: group counts (GrA, GrB, BrdA, BrdB)
- GrA / GrB: number of samples in group A / B that carry the variant.
- BrdA / BrdB: gene burden, the number of different variants in the gene of this row in group A / B. Two or more in one gene hint at a possible compound heterozygous recessive cause.
"Count strict" in the QC filters excludes filtered-out variants from these counts.
Source: Varbank Help; compound heterozygous hint general genetics knowledge

## Sample genotype columns: header and format
There is one column per selected sample. The header identifies the sample, e.g. A:PRID207:SID3261:AID100144:AHC-1P = group A, project 207, sample 3261, alignment 100144, name AHC-1P. A cell is a semicolon-separated list of key=value pairs, e.g. GT=0/1;ARF=0.57;DP=68;GQ=99;CI=HMPT;DNM=1;PPDNM=1.
Source: Varbank Help (format); example observed in Varbank data

## Sample genotype fields: GT, AF/ARF, DP, GQ, QD, Q
- GT: genotype; 0/1 heterozygous, 1/1 homozygous (a male hemizygous X variant also shows as 1/1).
- AF / ARF: allele read fraction, the share of reads with the variant allele; about 0.5 expected for 0/1 and about 1 for 1/1.
- QD: quality normalized by depth.
- DP: read depth at the position; below about 10-15 the call is unreliable. GQ: genotype quality (Phred, 99 highest, below 20 weak). Q: variant quality.
Source: Varbank Help (GT, AF, QD); observed in Varbank data (ARF, DP, GQ, Q); thresholds and hemizygous note general genetics knowledge

## Sample genotype fields: CI, CO and caller letters
CI (caller identity) lists the callers that found the variant and CO (caller overlap) the callers that agree; each letter is one caller: H HaplotypeCaller, L Platypus, M Mpileup, N NIST list (NA12878 positive), T DeNovoGear trio, R DeNovoGear pair, e ExomeDepth, f XHMM, g CoNIFER, 1 ROH. More callers agreeing means a more reliable call.
Source: Varbank Help

## Sample genotype fields: de novo, ROH and CNV values (DNM, PPDNM, LOD, RD, SQ, BF, ZRPKM)
- DNM=1: the variant was called de novo in a trio or pair. PP_DNM / PPDNM: posterior probability of the most likely de novo genotype configuration (0-1).
- LOD: ROH likelihood odds ratio.
- RD: XHMM mean normalized read depth (Z-score). SQ: XHMM Phred-scaled quality of some CNV event. BF: ExomeDepth Bayes factor. ZRPKM: CoNIFER mean normalized read depth (SVD Z-score).
Source: Varbank Help

## Sample genotype cells: empty cells and filter flags (QURUM, GATK_SNV_QD)
An empty sample cell means no call was made for that sample: the variant may be absent, or the position may not have been covered well enough. It is not proof of a 0/0 genotype, and an empty cell has no DP or GQ. Some cells contain flags such as QURUM=1 or GATK_SNV_QD=3.88; they appear to mark calls seen in the sample but removed by a quality filter (too few agreeing callers, low GATK QD). Their exact meaning is not documented in the Varbank help.
Source: observed in Varbank data; interpretation general genetics knowledge

## ROH details page
Runs of homozygosity are detected from runs of homozygous SNVs. The SNV details table lists the SNVs inside a predicted ROH so their quality can be reviewed: Chrom, Position, Alt, OK (used for ROH detection or not), Genotype (0/1 or 1/1), CIDT (callers), dbSNP overlap, AF_Popmax (max gnomAD population frequency), AF (mean gnomAD frequency), GQ, MQ, QD (higher is better) and overlapping Genes. High quality SNVs used: AF_POPMAX <= 0.8, GQ >= 99, VQSLOD >= 2, QD >= 6, MQ >= 60, FS <= 20, MQRankSum >= -2.5, ReadPosRankSum >= -2.5.
Source: Varbank Help

## Other Varbank pages (Alignments, Target coverage, CNV details, Downloads, Kinship, Explore genes)
- Alignments: a simple alignment viewer for a chosen dataset and region (chr:start-end), optionally with an Ensembl transcript.
- Target coverage: coverage statistics for self-defined regions or a predefined CDS database.
- CNV details/Gene coverage: review called CNVs (double-click a CNV on the Variants page) and gene coverage.
- Downloads: select rows and create download links for result files.
- Kinship: relationship between samples from the proportion of shared rare alleles; start it with "Show kinship".
- Explore genes: a table of all human genes with Entrez summary, Orphanet rare diseases, HGMD phenotypes and Mouse Genome Database information, with a "Full search" field.
Source: Varbank Help
