/* SequenceConstraint shift-off frontend for pinned MiniCPP v1.1.
 * Include after sequenceNurseN.hpp. Reuse the seven Sequence helpers and
 * the existing row-major search without changing the day-off contract.
 */
#ifndef SEQUENCECONSTRAINT_SEQUENCE_NURSE_N_SHIFT_OFF_HPP
#define SEQUENCECONSTRAINT_SEQUENCE_NURSE_N_SHIFT_OFF_HPP

const char* sequenceNurseNShiftOffProtocol() { return "sequence-nurse-n-shift-off-stdin-v1"; }

struct SequenceNurseNShiftOffInstance {
   int nurses;
   int horizon;
   bool shiftOffEnabled;
   bool demandEnabled;
   std::vector<std::vector<std::array<int, 2>>> hardShiftOff; // [1-based day, D/E/N=1/2/3].
   std::vector<std::array<int, 3>> demand;
};

SequenceNurseNShiftOffInstance readSequenceNurseNShiftOffInstance(std::istream& input)
{
   std::string protocol;
   if (!(input >> protocol) || protocol != sequenceNurseNShiftOffProtocol()) {
      throw std::invalid_argument("unexpected Sequence-N shift-off instance protocol");
   }
   const int nurses = readSequenceNurseNInteger(input, "nurses");
   const int horizon = readSequenceNurseNInteger(input, "horizon");
   if (nurses < 2 || horizon < 28 ||
       static_cast<long long>(nurses) * horizon >= std::numeric_limits<int>::max()) {
      throw std::invalid_argument("Sequence-N requires N>=2, H>=28 and N*H within int range");
   }
   const int shiftOff = readSequenceNurseNInteger(input, "shift-off enabled");
   const int demand = readSequenceNurseNInteger(input, "demand enabled");
   if (shiftOff > 1 || demand > 1) throw std::invalid_argument("enable flags must be 0 or 1");
   SequenceNurseNShiftOffInstance instance{nurses, horizon, shiftOff != 0, demand != 0, {}, {}};
   instance.hardShiftOff.resize(nurses);
   for (auto& entries : instance.hardShiftOff) {
      const int count = readSequenceNurseNInteger(input, "shift-off count");
      if (count > horizon) throw std::invalid_argument("shift-off count must be within 0..H");
      entries.reserve(count);
      int previous = 0;
      for (int i = 0; i < count; ++i) {
         const int day = readSequenceNurseNInteger(input, "shift-off day");
         const int shift = readSequenceNurseNInteger(input, "forbidden shift");
         if (day <= previous || day > horizon || shift < 1 || shift > 3) {
            throw std::invalid_argument("shift-off dates must be sorted/unique in 1..H with shifts in 1..3");
         }
         entries.push_back({day, shift});
         previous = day;
      }
   }
   instance.demand.resize(horizon);
   for (auto& day : instance.demand) {
      for (auto& count : day) {
         count = readSequenceNurseNInteger(input, "demand");
         if (count > nurses) throw std::invalid_argument("demand must be within 0..N");
      }
   }
   std::string extra;
   if (input >> extra) throw std::invalid_argument("trailing Sequence-N shift-off data");
   return instance;
}

void requireSequenceNurseNShiftOffProfile(const SequenceNurseConfig& config)
{
   const auto profile = sequenceNurseProfile(config.profileId);
   if (config.modelMode != profile.modelMode) {
      throw std::invalid_argument("shift-off model mode must match its named MiniCPP profile");
   }
}

SequenceNurseConfig parseSequenceNurseNShiftOffArgs(int argc, char* argv[])
{
   if ((argc != 4 && argc != 5) || std::string(argv[1]) != "--shift-off-instance-stdin" ||
       std::string(argv[2]) != "--profile" ||
       (argc == 5 && std::string(argv[4]) != "--verbose")) {
      throw std::invalid_argument("usage: sequenceNurse --shift-off-instance-stdin --profile ID [--verbose]");
   }
   auto config = sequenceNurseProfile(argv[3]);
   requireSequenceNurseNShiftOffProfile(config);
   config.verbose = argc == 5;
   return config;
}

void postSequenceNurseNHardShiftOff(CPSolver::Ptr cp, const Veci& variables,
                                   const SequenceNurseNShiftOffInstance& instance)
{
   for (int nurse = 0; nurse < instance.nurses; ++nurse) {
      for (const auto& entry : instance.hardShiftOff[nurse]) {
         cp->post(variables[nurse * instance.horizon + entry[0] - 1] != entry[1]);
      }
   }
}

void postSequenceNurseNShiftOffDemand(CPSolver::Ptr cp, const Veci& variables,
                                     const SequenceNurseNShiftOffInstance& instance,
                                     const SequenceNurseConfig& config)
{
   for (int day = 0; day < instance.horizon; ++day) {
      // No cumulative arrays or demand MDD for zero lower bounds.
      const auto& demand = instance.demand[day];
      if (demand[0] == 0 && demand[1] == 0 && demand[2] == 0) continue;
      Veci column(instance.nurses, variables.get_allocator());
      for (int nurse = 0; nurse < instance.nurses; ++nurse) {
         column[nurse] = variables[nurse * instance.horizon + day];
      }
      // Demand columns have a different variable order from nurse rows.
      // Keep one MDD per day, sharing only that day's positive bounds.
      auto shared = config.modelMode == 4 && config.sameMDD ? newSequenceMDD(cp, config) : nullptr;
      for (int shift = 1; shift <= 3; ++shift) {
         if (demand[shift - 1] > 0) {
            const SequenceSpec coverage{instance.nurses, demand[shift - 1], instance.nurses, {shift}};
            if (config.modelMode == 0) addCumulativeSequence(cp, column, coverage);
            else addAmongSequence(cp, shared, column, coverage, config);
         }
      }
      if (shared != nullptr) cp->post(shared);
   }
}

void postSequenceNurseNShiftOffModel(CPSolver::Ptr cp, const Veci& variables,
                                    const SequenceNurseNShiftOffInstance& instance,
                                    const SequenceNurseConfig& config)
{
   requireSequenceNurseNShiftOffProfile(config);
   for (int nurse = 0; nurse < instance.nurses; ++nurse) {
      Veci row(instance.horizon, variables.get_allocator());
      for (int day = 0; day < instance.horizon; ++day) row[day] = variables[nurse * instance.horizon + day];
      postNurseConstraints(cp, row, config);
   }
   if (instance.demandEnabled) postSequenceNurseNShiftOffDemand(cp, variables, instance, config);
   if (instance.shiftOffEnabled) postSequenceNurseNHardShiftOff(cp, variables, instance);
}

bool postSequenceNurseNShiftOffModelChecked(CPSolver::Ptr cp, const Veci& variables,
                                           const SequenceNurseNShiftOffInstance& instance,
                                           const SequenceNurseConfig& config)
{
   volatile bool feasible = true;
#if defined(CPPFAIL)
   try {
      postSequenceNurseNShiftOffModel(cp, variables, instance, config);
      cp->fixpoint();
   } catch (Status status) {
      if (status != Failure) throw;
      feasible = false;
   }
#else
   TRYFAIL
      try {
         postSequenceNurseNShiftOffModel(cp, variables, instance, config);
         cp->fixpoint();
      } catch (...) {
         ptr = old;
         throw;
      }
   ONFAIL
      feasible = false;
   ENDFAIL
#endif
   return feasible;
}

void writeSequenceNurseNShiftOffMetadata(const SequenceNurseNShiftOffInstance& instance,
                                        const SequenceNurseConfig& config)
{
   const auto field = [](const char* key, const auto& value) {
      std::cout << '"' << key << "\" : " << value << '\n';
   };
   long long shiftOffCount = 0, demandCount = 0;
   if (instance.shiftOffEnabled) {
      for (const auto& entries : instance.hardShiftOff) shiftOffCount += entries.size();
   }
   if (instance.demandEnabled) {
      for (const auto& day : instance.demand) for (int count : day) if (count > 0) ++demandCount;
   }
   field("nvars", "null");
   field("nclauses", "null");
   field("time_kind", "wall");
   field("enumeration_complete", "false");
   field("nurses", instance.nurses);
   field("horizon", instance.horizon);
   field("minicpp_instance_protocol", sequenceNurseNShiftOffProtocol());
   field("minicpp_shift_variables", static_cast<long long>(instance.nurses) * instance.horizon);
   field("hard_day_off_constraints", 0);
   field("hard_shift_off_constraints", shiftOffCount);
   field("demand_constraints", demandCount);
   field("sequence_constraint_families", 7);
   if (config.modelMode == 4) {
      field("decomposed_among_constraints", (7LL * instance.horizon - 79) * instance.nurses);
      field("demand_among_constraints", demandCount);
   } else {
      field("decomposed_among_constraints", "null");
      field("demand_among_constraints", "null");
   }
   field("haddock_profile", config.profileId);
   field("haddock_source", "minicpp_v1.1_58e42e4c060b");
   field("haddock_model_mode", config.modelMode);
   field("haddock_width", config.width);
   field("haddock_reboot_distance", config.maxRebootDistance);
   field("haddock_refinement_factor", config.refinementFactor);
   if (config.modelMode == 0) field("haddock_effective_max_refinements", "null");
   else field("haddock_effective_max_refinements", config.effectiveMaxRefinements());
   field("haddock_node_priority", config.nodePriority);
   field("haddock_node_priority_aggregate", config.nodePriorityAggregateStrategy);
   field("haddock_candidate_priority", config.candidatePriority);
   field("haddock_candidate_priority_aggregate", config.candidatePriorityAggregateStrategy);
   field("haddock_use_approx_equiv", config.useApproxEquiv ? 1 : 0);
   field("haddock_approx_then_exact", config.approxThenExact ? 1 : 0);
   field("haddock_approx_equiv_mode", config.approxEquivMode);
   field("haddock_equivalence_threshold", config.equivalenceThreshold);
   field("haddock_constraint_priority", 0);
   field("haddock_same_mdd", config.sameMDD ? 1 : 0);
   std::cout.flush();
}

std::vector<std::vector<int>> searchSequenceNurseNShiftOff(CPSolver::Ptr cp, const Veci& variables,
                                                         const SequenceNurseNShiftOffInstance& instance)
{
   // The existing search reads only N/H; no masks or demand are rebuilt here.
   const SequenceNurseNInstance dimensions{instance.nurses, instance.horizon, {}, {}};
   return searchSequenceNurseN(cp, variables, dimensions);
}

void solveSequenceNurseNShiftOff(CPSolver::Ptr cp, const SequenceNurseNShiftOffInstance& instance,
                                SequenceNurseConfig config)
{
   requireSequenceNurseNShiftOffProfile(config);
   config.nurses = instance.nurses;
   config.horizon = instance.horizon;
   validateSequenceNurseConfig(config);
   const auto start = std::chrono::steady_clock::now();
   auto variables = Factory::intVarArray(cp, instance.nurses * instance.horizon, 0, 3);
   writeSequenceNurseNShiftOffMetadata(instance, config);
   ScopedCoutSilencer silencer(!config.verbose);
   const bool postingFeasible = postSequenceNurseNShiftOffModelChecked(cp, variables, instance, config);
   std::vector<std::vector<int>> firstSchedule;
   if (postingFeasible) firstSchedule = searchSequenceNurseNShiftOff(cp, variables, instance);
   const auto end = std::chrono::steady_clock::now();
   silencer.restore();
   writeSequenceNurseNResult(firstSchedule, std::chrono::duration<double, std::milli>(end - start).count());
}

#endif
