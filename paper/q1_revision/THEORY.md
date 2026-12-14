# Theory for the revised paper (working name ROCAP)

Setting:
- Road graph G=(V,E) with shortest-path metric d.
- Prior π on V, estimated from the training split.
- A mechanism 𝓜 is a row-stochastic matrix, with 𝓜(o|v) = P(release o | true v).
- Joint distribution J(v,o) = π_v 𝓜(o|v). Release mass q_o = Σ_v J(v,o). Posterior P(v|o) = J(v,o)/q_o.
- Distortion (utility loss): U(𝓜) = Σ_{v,o} π_v 𝓜(o|v) d(v,o).
- Ball: B(h,η) = {v : d(v,h) ≤ η}.

## Definition 1: (η,γ)-posterior ball cap
𝓜 satisfies the cap if, for every release o with q_o>0 and every h ∈ V,
P(v ∈ B(h,η) | o) ≤ γ.

Interpretation: no observation lets any adversary localise the user within η metres with confidence above γ.
- This is a ρ1-to-ρ2 breach bound (Evfimievski et al., PODS'03) for the family of "ball" properties, stated per output.
- It is a worst-case (over outputs and guesses) version of radius-η reconstruction success (ReRo, Balle et al. S&P'22; Guerra-Balboa et al. PVLDB'26).
- With η=0, every posterior atom is at most γ, so at least ⌈1/γ⌉ candidate locations remain for each release. This is a Bayesian, prior-aware analogue of k-anonymity with k=1/γ.

Consequence: for any estimator ĥ(o), P(d(v,ĥ(o)) ≤ η) ≤ γ. So the radius-η attack success of the optimal Bayesian adversary is at most γ, under every attack strategy, including strategies that use side information already captured by π.

## Proposition 1: feasibility
Let κ(η) = max_h π(B(h,η)). The cap is satisfiable if and only if γ ≥ κ(η).

Proof.
- (⇐) The constant mechanism, which releases a fixed o0 for every v, has posterior equal to π. Its cap value is therefore κ(η) ≤ γ.
- (⇒) For any 𝓜 and any h, the prior ball mass is an average of posterior ball masses: π(B(h,η)) = Σ_o q_o P(B(h,η)|o). So max_o P(B(h,η)|o) ≥ π(B(h,η)). Taking the maximum over h gives the cap value ≥ κ(η). ∎

## The mechanism: utility-optimal capped LP
Minimise Σ_{v,o} π_v 𝓜(o|v) d(v,o) subject to:
- row-stochasticity of 𝓜, and 𝓜 ≥ 0;
- Σ_{v∈B(h,η)} π_v 𝓜(o|v) − γ Σ_v π_v 𝓜(o|v) ≤ 0 for all o, h.

The cap constraints are linear because they are multiplied through by q_o. A release with q_o=0 imposes nothing, so the program is exactly Definition 1. Only "maximal" balls are needed: if B(h,η)∩S ⊆ B(h',η)∩S on the support S of a column, the h constraint is implied by the h' constraint.

## Proposition 2: degeneracy of the error-maximising LP (why we do not use it)
The classical problem maximises E[d(v,ĥ*(o))] subject to U ≤ Dmax. Its value is min(Dmax, E_prior), where E_prior = min_h Σ_v π_v d(v,h).

Proof.
- Upper bound, part 1: the adversary can guess h=o, so err ≤ U ≤ Dmax.
- Upper bound, part 2: the adversary can ignore o and guess the prior median h0, so err ≤ E_prior.
- Achievability (Oya et al., CCS'17, "coin" mechanism): release v w.p. 1−p and h0 w.p. p.
  - The posterior after o=h0 is (1−p)π_{h0}δ_{h0} + pπ normalised. For p near 1 this is close to π, so the adversary's error there is close to E_prior.
  - After o≠h0 the adversary knows v=o exactly.
  - Hence err = p·E_prior(approximately) and U = p·Σπ_v d(v,h0) = p·E_prior. Choosing p = min(1, Dmax/E_prior) gives min(Dmax, E_prior) up to the h0 atom.

So under the average-error metric, a mechanism that reveals the exact location with probability 1−p is "optimal". This is a known flaw of that metric (Oya et al.), not a property specific to road networks.

We verified it exactly: on 40- and 80-node real subgraphs, OPT = Dmax until saturation.

The cap removes the pathology. The coin mechanism's release o=v (for v≠h0) has posterior δ_v, which violates any γ<1 at η=0.

## Proposition 3: post-processing and mixtures preserve the cap
(a) Post-processing. If 𝓜 satisfies the cap and R is any row-stochastic remapping of releases, then 𝓜R satisfies it.
- Each new release o' has posterior equal to a q-weighted average of posteriors of old releases.
- A ball probability is linear in the posterior, so an average of values ≤ γ is ≤ γ.

(b) Mixtures with a hidden index. Draw an index k with probability w_k and release o ~ 𝓜_k(·|v), without releasing k. If every 𝓜_k satisfies the cap, so does Σ_k w_k 𝓜_k.
- The posterior given o is a convex combination of the per-k posteriors, with weights P(k|o).
- Ball probability is linear, so the bound passes to the mixture.

Remark. If k is released, the guarantee still holds per k. A mixture can only help.

## Proposition 4: decomposition is exact
Let {R_1..R_m} partition V. Let each 𝓜_j map R_j into R_j, and satisfy the cap with respect to the conditional prior π|R_j and all guesses h ∈ V.

Then the block mechanism 𝓜 = ⊕𝓜_j satisfies the global cap with respect to π.

Proof. A release o ∈ R_j is produced only by senders in R_j. The posterior is therefore P(v|o) = π_v 𝓜_j(o|v)/Σ_{u∈R_j}π_u 𝓜_j(o|u), which is exactly the posterior under π|R_j. The ball probabilities coincide. ∎

Contrast with geo-indistinguishability. Hard-partition decomposition breaks a global ε-geo-ind guarantee: for v, v' in different regions, 𝓜(o|v)>0 while 𝓜(o|v')=0. The cap needs no such cross-region support. This is why the decomposition is sound for the cap and not for metric DP.

Cost. Decomposition is not free in utility: the global restricted LP (support = K nearest nodes) beat the partitioned version by 8–30% on subgraphs. So we use the global restricted LP as the mechanism and keep decomposition only as a scalability fallback.

## Proposition 5: support restriction gives a feasible mechanism and a certified bound
Restrict 𝓜(o|v) to o ∈ N_K(v), the K nearest nodes of v.
- Any feasible solution of the restricted LP is feasible for the full LP. Its value U_K is therefore an upper bound on OPT.
- Weak duality. For any ν ≥ 0 indexed by (o,h):
  LB(ν) = Σ_v π_v min_o [ d(v,o) + Σ_h ν_{oh}(1[d(v,h)≤η] − γ) ] ≤ OPT.
  - Lagrangian relaxation of the cap constraints leaves only row-stochasticity, which decouples over v.
  - Each row then puts all of its mass on the minimising o.
- Plugging in the restricted LP's optimal multipliers gives a certificate over ALL N² variables. The certified gap is (U_K − LB)/U_K.
- Cost: one N×N×N product, O(N³) with dense BLAS. This is a few seconds at N=3k and about a minute at N=11k.

On real subgraphs (n = 60, 120, 240), with K=40:
- U_K = OPT and the certificate is exact (LB = OPT) for n ≤ 120.
- At n=240, U_K is within 0.4–3.9% of OPT and the certified gap is 11–23%.

(Full-graph numbers will be filled in from evaluation/q1/full_globalK.py.)

## Proposition 6: snapshot cap vs sequences (honest limitation)
The cap is per report. For T reports of a stationary user, the joint posterior can concentrate, just as composition degrades DP.

What we do instead:
- Measure empirically against filtering, smoothing, Viterbi and second-order adversaries.
- Report the per-trajectory radius-η success.
- Note that a sequence-level cap would need constraints on products of 𝓜 (non-linear). We leave that open and state it as such.
