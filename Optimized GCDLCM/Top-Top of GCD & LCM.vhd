-- TOP OF GCD & LCM 3 BILANGAN 16-BIT (Merged Parallel + Fast-GCD + Fast Radix-4 Division)
library IEEE;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity top_gcd_lcm is
	port (
		A, B, C     : in  std_logic_vector(15 downto 0);
		start, clk  : in  std_logic;
		GCD         : out std_logic_vector(15 downto 0);
		LCM         : out std_logic_vector(47 downto 0);
		cycle_count : out std_logic_vector(15 downto 0);
		busy, done  : out std_logic
	);
end top_gcd_lcm;

architecture rtl of top_gcd_lcm is
	signal busy_GCD_1, busy_GCD_2, busy_GCD_3 : std_logic;
	signal busy_div_1, busy_div_2, busy_div_3, one_is_zero : std_logic;
	signal en_in, en_GCD_ABC, en_LCM_ABC : std_logic;
	signal start_GCD_1, start_GCD_2, start_GCD_3 : std_logic;
	signal start_div_1, start_div_2, start_div_3 : std_logic;
	signal sel_phase2, sel_LCM_zero, en_cycle, rst_cycle : std_logic;

	signal Q_A, Q_B, Q_C : std_logic_vector(15 downto 0);
	signal gcd3_in_A, gcd3_in_B : std_logic_vector(15 downto 0);
	signal D_GCD_1, D_GCD_2, D_GCD_3, Q_GCD_ABC : std_logic_vector(15 downto 0);
	signal D_A_div_GCD_AB, D_B_div_GCD_BC, D_C_div_GCD_CA : std_logic_vector(15 downto 0);
	signal M_mult_1, M_mult_2 : std_logic_vector(31 downto 0);
	signal M_mult_3, data_mux_LCM_zero : std_logic_vector(47 downto 0);
begin
	-- Register penyimpan 3 input utama
	reg_A: entity work.register_16_bit
	port map (D => A, en => en_in, clk => clk, Q => Q_A);

	reg_B: entity work.register_16_bit
	port map (D => B, en => en_in, clk => clk, Q => Q_B);

	reg_C: entity work.register_16_bit
	port map (D => C, en => en_in, clk => clk, Q => Q_C);

	-- Mux input untuk GCD_3 (Phase 1: C & A, Phase 2: Q_C & D_GCD_1)
	mux_gcd3_A: entity work.mux_2_to_1_16_bit
	port map (A => C, B => Q_C, sel => sel_phase2, data => gcd3_in_A);

	mux_gcd3_B: entity work.mux_2_to_1_16_bit
	port map (A => A, B => D_GCD_1, sel => sel_phase2, data => gcd3_in_B);

	-- 3 Unit Fast-GCD 16-bit Paralel
	GCD_1: entity work.gcd
	port map (A => A, B => B, start_GCD => start_GCD_1, clk => clk, D => D_GCD_1, busy_GCD => busy_GCD_1);

	GCD_2: entity work.gcd
	port map (A => B, B => C, start_GCD => start_GCD_2, clk => clk, D => D_GCD_2, busy_GCD => busy_GCD_2);

	GCD_3: entity work.gcd
	port map (A => gcd3_in_A, B => gcd3_in_B, start_GCD => start_GCD_3, clk => clk, D => D_GCD_3, busy_GCD => busy_GCD_3);

	-- 3 Unit Fast Radix-4 Division 16-bit Paralel (langsung baca register internal D_GCD_1..3)
	div_1: entity work.storing_division
	port map (A => Q_A, B => D_GCD_1, start => start_div_1, clk => clk, D => D_A_div_GCD_AB, busy => busy_div_1);

	div_2: entity work.storing_division
	port map (A => Q_B, B => D_GCD_2, start => start_div_2, clk => clk, D => D_B_div_GCD_BC, busy => busy_div_2);

	div_3: entity work.storing_division
	port map (A => Q_C, B => D_GCD_3, start => start_div_3, clk => clk, D => D_C_div_GCD_CA, busy => busy_div_3);

	-- Pohon Multiplier Kombinasional: (A/GCD_AB * GCD_ABC) * (B/GCD_BC * C/GCD_CA)
	mult_1: entity work.mult_16x16_bit
	port map (A => D_A_div_GCD_AB, B => D_GCD_3, M => M_mult_1);

	mult_2: entity work.mult_16x16_bit
	port map (A => D_B_div_GCD_BC, B => D_C_div_GCD_CA, M => M_mult_2);

	mult_3: entity work.mult_16x32_bit
	port map (A => M_mult_1(15 downto 0), B => M_mult_2, M => M_mult_3);

	mux_LCM_zero: entity work.mux_2_to_1_48_bit
	port map (A => M_mult_3, B => x"000000000000", sel => sel_LCM_zero, data => data_mux_LCM_zero);

	-- Register Output Final
	reg_GCD_ABC: entity work.register_16_bit
	port map (D => D_GCD_3, en => en_GCD_ABC, clk => clk, Q => Q_GCD_ABC);

	reg_LCM_ABC: entity work.register_48_bit
	port map (D => data_mux_LCM_zero, en => en_LCM_ABC, clk => clk, Q => LCM);

	-- Penghitung Siklus Clock
	timer_cycle: entity work.counter_16_bit
	port map (en => en_cycle, rst => rst_cycle, clk => clk, count => cycle_count);

	-- Master FSM 4-State
	FSM: entity work.fsm_top_gcd_lcm
	port map (
		start => start, clk => clk,
		busy_GCD_1 => busy_GCD_1, busy_GCD_2 => busy_GCD_2, busy_GCD_3 => busy_GCD_3,
		busy_div_1 => busy_div_1, busy_div_2 => busy_div_2, busy_div_3 => busy_div_3,
		one_is_zero => one_is_zero,
		en_in => en_in, en_GCD_ABC => en_GCD_ABC, en_LCM_ABC => en_LCM_ABC,
		start_GCD_1 => start_GCD_1, start_GCD_2 => start_GCD_2, start_GCD_3 => start_GCD_3,
		start_div_1 => start_div_1, start_div_2 => start_div_2, start_div_3 => start_div_3,
		sel_phase2 => sel_phase2, sel_LCM_zero => sel_LCM_zero,
		en_cycle => en_cycle, rst_cycle => rst_cycle, busy => busy, done => done
	);

	one_is_zero <= '1' when (unsigned(Q_A) = 0 OR unsigned(Q_B) = 0 OR unsigned(Q_C) = 0) else '0';
	GCD         <= Q_GCD_ABC;
end rtl;