-- FAST RADIX-4 STORING DIVISION 16 BIT (8 Siklus Normal, 1 Siklus Fast-Bypass)
library IEEE;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity storing_division is
	port (
		A, B       : in  std_logic_vector(15 downto 0);
		start, clk : in  std_logic;
		D          : out std_logic_vector(15 downto 0);
		busy       : out std_logic
	);
end storing_division;

architecture rtl of storing_division is
	signal last, is_first, fast_hit, load_fast : std_logic;
	signal en_A, load_A, en_B, en_D, en_count, rst_count : std_logic;
	signal B_out1, B_out2 : std_logic;
	signal D_srl2 : std_logic_vector(1 downto 0);
	signal A_init, A_iter, D_A, Q_A : std_logic_vector(31 downto 0);
	signal win1, win2, win2_restore, Q_B, D_fast : std_logic_vector(15 downto 0);
	signal R1, R2, B_pad, sub2_in_A : std_logic_vector(16 downto 0);
	signal count : std_logic_vector(3 downto 0);
begin
	mux_A: entity work.mux_2_to_1_32_bit
	port map (A => A_iter, B => A_init, sel => load_A, data => D_A);

	reg_A: entity work.register_32_bit
	port map (D => D_A, en => en_A, clk => clk, Q => Q_A);

	reg_B: entity work.register_16_bit
	port map (D => B, en => en_B, clk => clk, Q => Q_B);

	-- Langkah 1 Radix-4 (Bit MSB dari pasangan 2-bit)
	sub_1: entity work.subtractor_17_bit
	port map (A => Q_A(31 downto 15), B => B_pad, B_out => B_out1, R => R1);

	mux_win1: entity work.mux_2_to_1_16_bit
	port map (A => R1(15 downto 0), B => Q_A(30 downto 15), sel => B_out1, data => win1);

	-- Langkah 2 Radix-4 (Bit LSB dari pasangan 2-bit)
	sub2_in_A    <= win1 & Q_A(14);
	win2_restore <= win1(14 downto 0) & Q_A(14);

	sub_2: entity work.subtractor_17_bit
	port map (A => sub2_in_A, B => B_pad, B_out => B_out2, R => R2);

	mux_win2: entity work.mux_2_to_1_16_bit
	port map (A => R2(15 downto 0), B => win2_restore, sel => B_out2, data => win2);

	counter: entity work.counter_4_bit
	port map (en => en_count, rst => rst_count, clk => clk, count => count);

	shift_reg_D: entity work.srl_Lshift_register_16_bit
	port map (D_srl2 => D_srl2, D_fast => D_fast, load_fast => load_fast, en => en_D, clk => clk, Q => D);

	FSM: entity work.fsm_storing_division
	port map (
		start => start, clk => clk, last => last, fast_hit => fast_hit,
		en_A => en_A, load_A => load_A, en_B => en_B, en_D => en_D,
		load_fast => load_fast, en_count => en_count, rst_count => rst_count, busy => busy
	);

	A_init <= x"0000" & A;
	A_iter <= win2 & Q_A(13 downto 0) & "00";
	B_pad  <= '0' & Q_B;
	D_srl2 <= (NOT B_out1) & (NOT B_out2);

	-- Selesai dalam 8 siklus (count = 0..7)
	last     <= '1' when (count = "0111") else '0';
	is_first <= '1' when (count = "0000") else '0';

	-- Jalur pintas 1 siklus untuk pembagi umum (1, A, 2, 4, 8, 16)
	fast_hit <= is_first when (
	                unsigned(Q_B) = 1 OR
	                (unsigned(Q_B) /= 0 AND Q_B = Q_A(15 downto 0)) OR
	                unsigned(Q_B) = 2 OR
	                unsigned(Q_B) = 4 OR
	                unsigned(Q_B) = 8 OR
	                unsigned(Q_B) = 16
	            ) else '0';

	D_fast <= Q_A(15 downto 0)           when (unsigned(Q_B) = 1) else
	          x"0001"                    when (Q_B = Q_A(15 downto 0)) else
	          "0"    & Q_A(15 downto 1)  when (unsigned(Q_B) = 2) else
	          "00"   & Q_A(15 downto 2)  when (unsigned(Q_B) = 4) else
	          "000"  & Q_A(15 downto 3)  when (unsigned(Q_B) = 8) else
	          "0000" & Q_A(15 downto 4);
end rtl;